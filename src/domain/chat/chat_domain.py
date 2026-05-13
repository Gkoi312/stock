from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

SUMMARY_THRESHOLD = 8   # 累计轮数达到此值时触发压缩
RECENT_KEEP = 6         # 压缩后保留最近 N 条消息


def should_compress(turn_count: int) -> bool:
    """每隔 SUMMARY_THRESHOLD 轮触发一次压缩"""
    return turn_count > 0 and turn_count % SUMMARY_THRESHOLD == 0


def build_compress_prompt(history: list) -> str:
    """把 history（LangChain message 列表）格式化成摘要用的文本"""
    lines = []
    for m in history:
        if isinstance(m, SystemMessage):
            continue
        role = "用户" if isinstance(m, HumanMessage) else "AI"
        lines.append(f"{role}：{m.content}")
    return "\n".join(lines)


def apply_summary_to_history(summary: str, recent_messages: list) -> list:
    """
    用摘要替换旧消息，返回新 history：
    [SystemMessage(摘要)] + 最近 N 条
    """
    summary_msg = SystemMessage(content=f"[历史对话摘要]\n{summary}")
    return [summary_msg] + recent_messages


def db_rows_to_lc(rows) -> list:
    """把 DB ChatMessage ORM 对象或 dict 列表转成 LangChain message"""
    result = []
    for r in rows:
        role = r.role if hasattr(r, "role") else r["role"]
        content = r.content if hasattr(r, "content") else r["content"]
        if role == "user":
            result.append(HumanMessage(content=content))
        elif role == "assistant":
            result.append(AIMessage(content=content))
    return result
