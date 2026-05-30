import logging
from typing import Iterator

from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage

from src.agents.agent_config import (
    get_deepseek_llm, get_deepseek_llm_no_thinking,
    get_deepseek_v4_llm, get_deepseek_v4_llm_no_thinking,
    get_deepseek_v4_flash_1m_llm, get_deepseek_v4_flash_1m_llm_no_thinking,
    get_doubao_llm, get_doubao_llm_no_thinking,
)
from src.application.chat.chat_application import chat_app
from src.database import MySQLDatabase

logger = logging.getLogger(__name__)

def _build_system_prompt() -> str:
    from datetime import datetime
    today = datetime.now().strftime("%Y年%m月%d日")
    return f"""你是一名拥有丰富经验的 A 股量化投资助手，专注于股票技术分析、板块研究和市场情绪判断。

今日日期：{today}

你可以帮助用户：
- 分析个股的量化分析结论（技术信号、评分、风险等级）
- 分析板块整体强弱
- 分析技术指标历史趋势
- 解读市场整体多空格局
- 分析最新博主观点摘要
- 联网检索金融市场新闻（调用新闻工具时，请以当前日期为基准筛选近期内容）
- 执行用户指定的量化策略任务

回答要求：
- 语言简洁专业，结论明确
- 涉及具体数据时直接给出，不要模糊表达
- 不确定的内容直接说明，不要猜测
"""

MAX_TOOL_ROUNDS = 5
MAX_TOOL_CALLS_PER_ROUND = 3   # 每轮最多并发调用工具数
MAX_TOOL_CALLS_TOTAL = 10      # 单次对话最多调用工具总次数


def _tool_label(name: str, tool_map: dict = None) -> str:
    if tool_map and name in tool_map:
        # 取 description 第一句作为标签（句号/换行前）
        desc = tool_map[name].description or ""
        label = desc.split("。")[0].split("\n")[0][:20]
        if label:
            return label
    return name.replace("_", " ")


def _get_llm(model: str):
    if model == "deepseek":
        return get_deepseek_llm()
    if model == "deepseek-v4":
        return get_deepseek_v4_llm()
    if model == "deepseek-v4-flash-1m":
        return get_deepseek_v4_flash_1m_llm()
    return get_doubao_llm()


def _get_tool_llm(model: str):
    """工具调用阶段禁用思考模式，避免 reasoning_content 回传报错"""
    if model == "deepseek":
        return get_deepseek_llm_no_thinking()
    if model == "deepseek-v4":
        return get_deepseek_v4_llm_no_thinking()
    if model == "deepseek-v4-flash-1m":
        return get_deepseek_v4_flash_1m_llm_no_thinking()
    return get_doubao_llm_no_thinking()


def chat_stream(
    message: str,
    session_id: str | None,
    model: str = "doubao",
    db: MySQLDatabase = None,
    user_id: int = None,
) -> Iterator[dict]:
    """
    流式对话，逐块 yield dict：
      {"type": "session_id", "content": "xxx"}
      {"type": "tool_call",  "content": "查询个股分析 · 000001"}
      {"type": "thinking",   "content": "..."}
      {"type": "token",      "content": "..."}
      {"type": "done"}
      {"type": "error",      "content": "..."}
    """
    # ── 安全检测 ──
    try:
        from src.guardrails.guard import check_input
        blocked = check_input(message)
        if blocked:
            yield {"type": "session_id", "content": session_id or ""}
            yield {"type": "token", "content": blocked}
            yield {"type": "done"}
            return
    except Exception as e:
        logger.warning(f"Guardrails 跳过: {e}")

    # ── 加载 session（委托给 Application 层）──
    session_id, chat_session = chat_app.load_session(user_id, session_id)
    history = chat_session.get_lc_context()
    yield {"type": "session_id", "content": session_id}

    llm = _get_llm(model)
    tool_llm = _get_tool_llm(model)

    messages = [SystemMessage(content=_build_system_prompt())] + history + [HumanMessage(content=message)]

    # ── 初始化工具 ──
    tools = []
    if db is not None:
        try:
            from src.agents.chat.tools import create_tools
            tools = create_tools(db)
        except Exception as e:
            logger.warning(f"工具初始化失败: {e}")

    try:
        full_content = ""

        # ── 阶段一：工具调用（独立消息列表，非思考 LLM）──
        # 与最终流式阶段的消息列表隔离，避免 reasoning_content 混入
        tool_results: list[str] = []
        total_tool_calls = 0
        if tools:
            tool_messages = list(messages)
            llm_with_tools = tool_llm.bind_tools(tools)
            tool_map = {t.name: t for t in tools}

            for _ in range(MAX_TOOL_ROUNDS):
                response = llm_with_tools.invoke(tool_messages)
                if not response.tool_calls:
                    break
                tool_messages.append(response)

                for i, tc in enumerate(response.tool_calls):
                    name = tc["name"]
                    args = tc.get("args", {})

                    # 超出每轮限制的 tool call 补占位 ToolMessage，避免 API 报错
                    if i >= MAX_TOOL_CALLS_PER_ROUND or total_tool_calls >= MAX_TOOL_CALLS_TOTAL:
                        tool_messages.append(ToolMessage(content="已跳过（超出本轮调用限制）", tool_call_id=tc["id"]))
                        continue

                    label = _tool_label(name, tool_map)
                    arg_hint = "、".join(str(v) for v in args.values()) if args else ""
                    yield {"type": "tool_call", "content": f"{label}{' · ' + arg_hint if arg_hint else ''}"}

                    tool_fn = tool_map.get(name)
                    if tool_fn:
                        try:
                            result = tool_fn.invoke(args)
                        except Exception as e:
                            result = f"工具调用失败: {e}"
                    else:
                        result = f"未找到工具: {name}"

                    tool_messages.append(ToolMessage(content=str(result), tool_call_id=tc["id"]))
                    tool_results.append(f"[{name}]\n{result}")
                    total_tool_calls += 1

                if total_tool_calls >= MAX_TOOL_CALLS_TOTAL:
                    break

        # ── 阶段二：流式输出（思考 LLM，干净消息列表）──
        if tool_results:
            tool_context = "\n\n".join(tool_results)
            stream_messages = [SystemMessage(content=_build_system_prompt())] + history + [
                HumanMessage(content=f"{message}\n\n---\n以下是工具查询到的数据，请基于此给出分析：\n{tool_context}")
            ]
        else:
            stream_messages = messages

        thinking_buf = ""
        in_thinking = False

        for chunk in llm.stream(stream_messages):
            delta = chunk.content if hasattr(chunk, "content") else ""
            if not delta:
                continue

            if not in_thinking and "<think>" in delta:
                pre, _, rest = delta.partition("<think>")
                if pre:
                    full_content += pre
                    yield {"type": "token", "content": pre}
                thinking_buf = rest
                in_thinking = True
                continue

            if in_thinking:
                if "</think>" in delta:
                    think_part, _, post = delta.partition("</think>")
                    thinking_buf += think_part
                    yield {"type": "thinking", "content": thinking_buf}
                    thinking_buf = ""
                    in_thinking = False
                    if post:
                        full_content += post
                        yield {"type": "token", "content": post}
                else:
                    thinking_buf += delta
                continue

            full_content += delta
            yield {"type": "token", "content": delta}

        if in_thinking and thinking_buf:
            yield {"type": "thinking", "content": thinking_buf}

        # ── 保存本轮 + 按需压缩（委托给 Application 层）──
        chat_app.save_turn(chat_session, message, full_content, llm)

        yield {"type": "done"}

    except Exception as e:
        logger.error(f"chat_stream 异常: {e}", exc_info=True)
        yield {"type": "error", "content": str(e)}


def clear_session(session_id: str):
    """清除内存缓存（DB 删除由 app.py 通过 chat_app.delete_session 处理）"""
    from src.application.chat.chat_application import _cache
    _cache.pop(session_id, None)
