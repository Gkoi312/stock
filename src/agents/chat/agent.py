import logging
import uuid
from typing import Iterator

from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage

from src.agents.agent_config import get_deepseek_llm, get_deepseek_llm_no_thinking, get_doubao_llm, get_doubao_llm_no_thinking
from src.database import MySQLDatabase

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名拥有丰富经验的 A 股量化投资助手，专注于股票技术分析、板块研究和市场情绪判断。

你可以帮助用户：
- 分析个股的量化分析结论（技术信号、评分、风险等级）
- 分析板块整体强弱
- 分析技术指标历史趋势
- 解读市场整体多空格局
- 分析最新博主观点摘要

回答要求：
- 语言简洁专业，结论明确
- 涉及具体数据时直接给出，不要模糊表达
- 不确定的内容直接说明，不要猜测


"""

MAX_HISTORY = 20
MAX_TOOL_ROUNDS = 5

# 内存缓存：session_id -> list[LangChain message]，避免每次请求都查 DB
_sessions: dict = {}


def _get_llm(model: str):
    if model == "deepseek":
        return get_deepseek_llm()
    return get_doubao_llm()


def _get_tool_llm(model: str):
    """工具调用阶段用禁止思考的 LLM，避免 reasoning_content 回传报错"""
    if model == "deepseek":
        return get_deepseek_llm_no_thinking()
    return get_doubao_llm_no_thinking()


def _db_messages_to_lc(rows: list[dict]) -> list:
    """把 DB 里的 {role, content} 转成 LangChain message 对象"""
    result = []
    for r in rows:
        if r['role'] == 'user':
            result.append(HumanMessage(content=r['content']))
        elif r['role'] == 'assistant':
            result.append(AIMessage(content=r['content']))
    return result


def _get_or_create_session(
    session_id: str | None,
    user_id: int | None,
    db: MySQLDatabase | None,
) -> tuple[str, list]:
    """
    返回 (session_id, history_list)。
    优先用内存缓存；缓存未命中时从 DB 加载；全新 session 时在 DB 里创建记录。
    """
    # 已在内存中
    if session_id and session_id in _sessions:
        return session_id, _sessions[session_id]

    # 新 session
    if not session_id:
        session_id = str(uuid.uuid4())
        if db and user_id:
            try:
                db.create_chat_session(session_id, user_id)
            except Exception as e:
                logger.warning(f"创建 chat_session 记录失败: {e}")
        _sessions[session_id] = []
        return session_id, _sessions[session_id]

    # session_id 有值但不在内存 → 从 DB 加载
    history = []
    if db:
        try:
            rows = db.get_chat_messages(session_id)
            history = _db_messages_to_lc(rows)
            # session 不存在于 DB（可能是旧数据）时补建记录
            if not rows and user_id:
                db.create_chat_session(session_id, user_id)
        except Exception as e:
            logger.warning(f"加载 chat 历史失败: {e}")

    _sessions[session_id] = history
    return session_id, history


def _trim_history(history: list) -> list:
    if len(history) > MAX_HISTORY:
        return history[-MAX_HISTORY:]
    return history


_TOOL_LABELS = {
    "get_stock_analysis": "查询个股分析",
    "get_sector_stocks": "查询板块个股",
    "get_blog_insights": "获取博主观点",
    "get_stock_indicators_history": "查询技术指标历史",
}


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
    session_id, history = _get_or_create_session(session_id, user_id, db)
    yield {"type": "session_id", "content": session_id}

    messages = [SystemMessage(content=SYSTEM_PROMPT)] + history + [HumanMessage(content=message)]
    llm = _get_llm(model)
    tool_llm = _get_tool_llm(model)

    tools = []
    if db is not None:
        try:
            from src.agents.chat.tools import create_tools
            tools = create_tools(db)
        except Exception as e:
            logger.warning(f"工具初始化失败: {e}")

    try:
        full_content = ""

        # ── 阶段一：工具调用（独立消息列表，使用非思考 LLM）──
        tool_results: list[str] = []
        if tools:
            tool_messages = list(messages)
            llm_with_tools = tool_llm.bind_tools(tools)
            tool_map = {t.name: t for t in tools}

            for _ in range(MAX_TOOL_ROUNDS):
                response = llm_with_tools.invoke(tool_messages)
                if not response.tool_calls:
                    break
                tool_messages.append(response)

                for tc in response.tool_calls:
                    name = tc["name"]
                    args = tc.get("args", {})
                    label = _TOOL_LABELS.get(name, name)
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

        # ── 阶段二：流式输出最终答案（思考 LLM，干净消息列表）──
        if tool_results:
            tool_context = "\n\n".join(tool_results)
            stream_messages = [SystemMessage(content=SYSTEM_PROMPT)] + history + [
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

        # ── 保存本轮到内存缓存 + DB ──
        history.append(HumanMessage(content=message))
        history.append(AIMessage(content=full_content))
        _sessions[session_id] = _trim_history(history)

        if db and user_id:
            try:
                db.save_chat_message(session_id, 'user', message)
                db.save_chat_message(session_id, 'assistant', full_content)
                # 第一条消息作为 session 标题
                if len(history) == 2:
                    title = message[:50] + ('…' if len(message) > 50 else '')
                    db.update_session_title(session_id, title)
            except Exception as e:
                logger.warning(f"保存 chat 消息失败: {e}")

        yield {"type": "done"}

    except Exception as e:
        logger.error(f"chat_stream 异常: {e}", exc_info=True)
        yield {"type": "error", "content": str(e)}


def clear_session(session_id: str):
    _sessions.pop(session_id, None)
