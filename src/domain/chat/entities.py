from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from src.domain.chat.value_objects import Message
from src.domain.chat.events import TurnAdded, HistoryCompressed

SUMMARY_THRESHOLD = 8   # 每满 N 轮触发一次压缩
RECENT_KEEP = 6         # 压缩后保留最近 N 条消息


class ChatSession:
    """
    聚合根 — 封装对话 session 的所有业务行为与规则。
    不依赖任何 DB / HTTP / LLM 框架，可独立单元测试。
    """

    def __init__(
        self,
        session_id: str,
        user_id: int,
        title: str = "新对话",
        turn_count: int = 0,
        summary: str | None = None,
    ):
        self.session_id = session_id
        self.user_id = user_id
        self.title = title
        self.turn_count = turn_count
        self.summary = summary

        self._messages: list[Message] = []       # 当前已加载的消息（最近 N 条）
        self._pending: list[Message] = []         # 本次新增、待持久化的消息
        self._domain_events: list = []            # 本轮产生的领域事件

    # ── 恢复 ──────────────────────────────────────────────────────────

    def restore_messages(self, messages: list[Message]) -> None:
        """仓储加载时调用，将持久化消息恢复到聚合内（不产生事件）"""
        self._messages = list(messages)

    # ── 核心业务行为 ──────────────────────────────────────────────────

    def add_turn(self, user_content: str, ai_content: str) -> None:
        """
        完成一轮对话：追加消息、递增轮数、首轮设标题、记录领域事件。
        """
        user_msg = Message(role="user", content=user_content)
        ai_msg = Message(role="assistant", content=ai_content)

        self._messages.append(user_msg)
        self._messages.append(ai_msg)
        self._pending.extend([user_msg, ai_msg])

        self.turn_count += 1

        if self.turn_count == 1:
            self.title = user_content[:50] + ("…" if len(user_content) > 50 else "")

        self._domain_events.append(TurnAdded(self.session_id, self.turn_count))

    def needs_compression(self) -> bool:
        """业务规则：每满 SUMMARY_THRESHOLD 轮触发压缩"""
        return self.turn_count > 0 and self.turn_count % SUMMARY_THRESHOLD == 0

    def apply_compression(self, summary: str) -> None:
        """
        业务操作：摘要压缩。
        旧消息裁剪为最近 RECENT_KEEP 条，摘要写入聚合，记录领域事件。
        """
        old_count = len(self._messages)
        self._messages = self._messages[-RECENT_KEEP:]
        self.summary = summary
        self._domain_events.append(
            HistoryCompressed(
                session_id=self.session_id,
                old_message_count=old_count,
                new_message_count=len(self._messages),
                summary_length=len(summary),
            )
        )

    def build_compress_text(self) -> str:
        """生成给 LLM 的摘要素材（排除最近 RECENT_KEEP 条）"""
        old = self._messages[:-RECENT_KEEP] if len(self._messages) > RECENT_KEEP else []
        lines = []
        for m in old:
            role = "用户" if m.role == "user" else "AI"
            lines.append(f"{role}：{m.content}")
        return "\n".join(lines)

    # ── 查询 ──────────────────────────────────────────────────────────

    def get_lc_context(self) -> list:
        """返回 LangChain message 列表（摘要 + 最近消息），供 LLM 调用"""
        result = []
        if self.summary:
            result.append(SystemMessage(content=f"[历史对话摘要]\n{self.summary}"))
        for m in self._messages:
            if m.role == "user":
                result.append(HumanMessage(content=m.content))
            elif m.role == "assistant":
                result.append(AIMessage(content=m.content))
        return result

    def get_display_messages(self) -> list[dict]:
        """返回给前端展示的消息列表"""
        return [{"role": m.role, "content": m.content} for m in self._messages]

    def to_summary_dict(self) -> dict:
        """返回 session 列表用的简洁信息（不含消息内容）"""
        return {
            "id": self.session_id,
            "title": self.title,
            "turn_count": self.turn_count,
        }

    # ── 内部辅助 ─────────────────────────────────────────────────────

    @property
    def pending_messages(self) -> list[Message]:
        return list(self._pending)

    def clear_pending(self) -> None:
        self._pending.clear()

    def pop_events(self) -> list:
        events, self._domain_events = self._domain_events, []
        return events
