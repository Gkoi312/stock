import asyncio
import logging

logger = logging.getLogger(__name__)

_mcp_tools: list | None = None


def _run_sync(coro, timeout: int = 30):
    """
    手动创建 event loop，避免 asyncio.run() 调用 shutdown_default_executor()
    （该方法会启动额外线程等 HTTP 连接关闭，导致 LangGraph ThreadPoolExecutor.join() 卡死）。
    """
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(asyncio.wait_for(coro, timeout=timeout))
    except asyncio.TimeoutError:
        raise TimeoutError(f"MCP 工具调用超时（>{timeout}s）")
    finally:
        # 取消残留任务，避免 "Task was destroyed but it is pending" 警告
        try:
            pending = asyncio.all_tasks(loop)
            if pending:
                loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        except Exception:
            pass
        loop.close()
        asyncio.set_event_loop(None)


def _make_sync_tool(async_tool):
    """把 async MCP tool 包成可同步 invoke 的工具（保留原 schema）"""
    coroutine = async_tool.coroutine

    def sync_fn(**kwargs):
        return _run_sync(coroutine(**kwargs))

    return async_tool.model_copy(update={"func": sync_fn, "coroutine": None})


def get_mcp_tools(url: str = "http://localhost:8083/mcp") -> list:
    """
    加载 akshare-one-mcp 暴露的工具列表，包装为同步工具后全局缓存。
    server 未启动时静默返回空列表，不影响其他工具正常使用。
    """
    global _mcp_tools
    if _mcp_tools is not None:
        return _mcp_tools

    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient

        async def _load():
            client = MultiServerMCPClient({
                "akshare": {
                    "url": url,
                    "transport": "streamable_http",
                }
            })
            return await client.get_tools()

        async_tools = _run_sync(_load())
        _mcp_tools = [_make_sync_tool(t) for t in async_tools]
        logger.info(f"MCP 工具加载成功: {[t.name for t in _mcp_tools]}")
        return _mcp_tools
    except Exception as e:
        logger.warning(f"MCP 工具加载失败（akshare-one-mcp 未启动？）: {e}")
        _mcp_tools = []
        return []
