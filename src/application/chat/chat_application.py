import logging
import uuid

from langchain_core.messages import SystemMessage, HumanMessage

from src.domain.chat.entities import ChatSession
from src.domain.chat.repository import IChatRepository
from src.infrastructure.chat.mysql_repository import MySQLChatRepository

logger = logging.getLogger(__name__)

# 进程内缓存：session_id → ChatSession 聚合根
# 避免每条消息都重新从 DB 重建聚合
_cache: dict[str, ChatSession] = {}


class ChatApplication:
    """
    Application 层 — 编排用例，不含业务规则。
    业务规则在 ChatSession 聚合根里；持久化通过 IChatRepository 接口。
    """

    def __init__(self, repo: IChatRepository):
        self._repo = repo

    # ── 加载 session ─────────────────────────────────────────────────

    def load_session(
        self, user_id: int, session_id: str | None
    ) -> tuple[str, ChatSession]:
        """
        返回 (session_id, ChatSession 聚合根)。
        优先命中内存缓存；未命中则从仓储加载；全新时创建。
        """
        if session_id and session_id in _cache:
            return session_id, _cache[session_id]

        if not session_id:
            session_id = str(uuid.uuid4())
            session = self._repo.create(session_id, user_id)
            _cache[session_id] = session
            return session_id, session

        session = self._repo.load(session_id, user_id)
        if not session:
            # session 不属于该用户或不存在，重新创建
            session = self._repo.create(session_id, user_id)

        _cache[session_id] = session
        return session_id, session

    # ── 保存一轮对话 ─────────────────────────────────────────────────

    def save_turn(
        self,
        session: ChatSession,
        user_msg: str,
        ai_msg: str,
        llm,
    ) -> None:
        """
        调聚合根完成本轮，持久化，按需触发压缩。
        """
        session.add_turn(user_msg, ai_msg)

        # 持久化新消息 + 更新字段
        self._repo.save(session)

        # 检查是否需要压缩（业务规则在聚合根里）
        if session.needs_compression() and llm:
            self._compress(session, llm)

        # 消费领域事件（当前仅记录日志，可扩展为消息总线）
        for event in session.pop_events():
            logger.info(f"[DomainEvent] {event}")

    # ── 摘要压缩 ─────────────────────────────────────────────────────

    def _compress(self, session: ChatSession, llm) -> None:
        text = session.build_compress_text()
        if not text:
            return

        try:
            resp = llm.invoke([
                SystemMessage(content=(
                    "你是对话摘要助手。请将以下股票投资对话压缩成简洁摘要，"
                    "保留：关注的股票代码与名称、关键分析结论、用户的投资偏好。"
                    "摘要控制在300字以内，用中文输出。"
                )),
                HumanMessage(content=f"请压缩以下对话：\n\n{text}"),
            ])
            session.apply_compression(resp.content)
            self._repo.save(session)   # 持久化摘要
            logger.info(f"session {session.session_id} 摘要压缩完成")
        except Exception as e:
            logger.warning(f"摘要压缩失败: {e}")

    # ── 删除 session ─────────────────────────────────────────────────

    def delete_session(self, session_id: str, user_id: int) -> bool:
        _cache.pop(session_id, None)
        return self._repo.delete(session_id, user_id)

    # ── 查询接口（供 Flask 路由调用）────────────────────────────────

    def list_sessions(self, user_id: int) -> list[dict]:
        sessions = self._repo.list_by_user(user_id)
        return [s.to_summary_dict() for s in sessions]

    def get_session_messages(self, session_id: str, user_id: int) -> list[dict] | None:
        session = self._repo.load(session_id, user_id)
        if not session:
            return None
        return session.get_display_messages()


# 模块级单例，注入 MySQL 仓储实现
chat_app = ChatApplication(repo=MySQLChatRepository())
