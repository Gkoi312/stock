import logging
from typing import Optional

from src.db.engine import get_db_session
from src.db.mappers.chat_mapper import ChatMapper
from src.domain.chat.entities import ChatSession, RECENT_KEEP
from src.domain.chat.repository import IChatRepository
from src.domain.chat.value_objects import Message

logger = logging.getLogger(__name__)

_mapper = ChatMapper()


class MySQLChatRepository(IChatRepository):
    """
    IChatRepository 的 MySQL 实现。
    Domain 层不知道此类的存在，只依赖接口。
    """

    def load(self, session_id: str, user_id: int) -> Optional[ChatSession]:
        try:
            with get_db_session() as db:
                orm = _mapper.get_session(db, session_id, user_id)
                if not orm:
                    return None

                session = ChatSession(
                    session_id=orm.id,
                    user_id=orm.user_id,
                    title=orm.title or "新对话",
                    turn_count=orm.turn_count or 0,
                    summary=orm.summary,
                )

                rows = _mapper.get_recent_messages(db, session_id, RECENT_KEEP)
                session.restore_messages(
                    [Message(role=r.role, content=r.content) for r in rows]
                )
                return session
        except Exception as e:
            logger.error(f"load session {session_id} 失败: {e}")
            return None

    def create(self, session_id: str, user_id: int) -> ChatSession:
        try:
            with get_db_session() as db:
                _mapper.create_session(db, session_id, user_id)
        except Exception as e:
            logger.error(f"create session {session_id} 失败: {e}")
        return ChatSession(session_id=session_id, user_id=user_id)

    def save(self, session: ChatSession) -> None:
        """
        持久化聚合根的变更：
        - 新增消息（pending_messages）
        - session 字段（title / summary / turn_count）
        """
        try:
            with get_db_session() as db:
                for msg in session.pending_messages:
                    _mapper.save_message(db, session.session_id, msg.role, msg.content)

                _mapper.update_fields(db, session.session_id, {
                    "title": session.title,
                    "turn_count": session.turn_count,
                    "summary": session.summary,
                })

            session.clear_pending()
        except Exception as e:
            logger.error(f"save session {session.session_id} 失败: {e}")

    def delete(self, session_id: str, user_id: int) -> bool:
        try:
            with get_db_session() as db:
                return _mapper.delete_session(db, session_id, user_id)
        except Exception as e:
            logger.error(f"delete session {session_id} 失败: {e}")
            return False

    def list_by_user(self, user_id: int) -> list[ChatSession]:
        try:
            with get_db_session() as db:
                rows = _mapper.get_user_sessions(db, user_id)
                return [
                    ChatSession(
                        session_id=r.id,
                        user_id=r.user_id,
                        title=r.title or "新对话",
                        turn_count=r.turn_count or 0,
                        summary=r.summary,
                    )
                    for r in rows
                ]
        except Exception as e:
            logger.error(f"list_by_user {user_id} 失败: {e}")
            return []
