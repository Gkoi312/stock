import asyncio
import logging
import threading
import time

logger = logging.getLogger(__name__)

_loop: asyncio.AbstractEventLoop | None = None
_mcp_tools: list | None = None


def _start_loop():
    global _loop
    _loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_loop)
    _loop.run_forever()


def _get_loop() -> asyncio.AbstractEventLoop:
    global _loop
    if _loop is None or not _loop.is_running():
        t = threading.Thread(target=_start_loop, daemon=True, name="mcp-asyncio-loop")
        t.start()
        while _loop is None or not _loop.is_running():
            time.sleep(0.01)
    return _loop


def _run_sync(coro, timeout: int = 15):
    future = asyncio.run_coroutine_threadsafe(coro, _get_loop())
    return future.result(timeout=timeout)


def _make_sync_tool(async_tool):
    """把 async MCP tool 包成可同步 invoke 的工具（保留原 schema）"""
    coroutine = async_tool.coroutine

    def sync_fn(**kwargs):
        return _run_sync(coroutine(**kwargs))

    return async_tool.model_copy(update={"func": sync_fn, "coroutine": None})


def get_mcp_tools(url: str = "http://localhost:8082/mcp") -> list:
    """
    加载 akshare-one-mcp 暴露的工具列表，包装为同步工具后全局缓存。
    server 未启动时静默返回空列表，不影响其他工具正常使用。
    """
    global _mcp_tools
    if _mcp_tools is not None:
        return _mcp_tools

    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient

        client = MultiServerMCPClient({
            "akshare": {
                "url": url,
                "transport": "http",
            }
        })
        async_tools = _run_sync(client.get_tools())
        _mcp_tools = [_make_sync_tool(t) for t in async_tools]
        logger.info(f"MCP 工具加载成功: {[t.name for t in _mcp_tools]}")
        return _mcp_tools
    except Exception as e:
        logger.warning(f"MCP 工具加载失败（akshare-one-mcp 未启动？）: {e}")
        _mcp_tools = []
        return []
