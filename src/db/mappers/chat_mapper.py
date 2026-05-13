from typing import List, Optional
from sqlalchemy.orm import Session
from src.db.models.chat import ChatSession, ChatMessage


class ChatMapper:

    # ── Session ───────────────────────────────────────────────────────

    def get_session(self, session: Session, session_id: str, user_id: int) -> Optional[ChatSession]:
        return (
            session.query(ChatSession)
            .filter_by(id=session_id, user_id=user_id)
            .first()
        )

    def get_user_sessions(self, session: Session, user_id: int) -> List[ChatSession]:
        return (
            session.query(ChatSession)
            .filter_by(user_id=user_id)
            .order_by(ChatSession.updated_at.desc())
            .all()
        )

    def create_session(
        self,
        session: Session,
        session_id: str,
        user_id: int,
        title: str = "新对话",
    ) -> ChatSession:
        obj = ChatSession(id=session_id, user_id=user_id, title=title)
        session.add(obj)
        session.flush()
        return obj

    def update_fields(self, session: Session, session_id: str, fields: dict) -> None:
        """批量更新 session 字段（title / summary / turn_count 等）"""
        if fields:
            session.query(ChatSession).filter_by(id=session_id).update(fields)

    def delete_session(self, session: Session, session_id: str, user_id: int) -> bool:
        obj = self.get_session(session, session_id, user_id)
        if not obj:
            return False
        session.delete(obj)   # cascade 删 messages
        session.flush()
        return True

    # ── Messages ──────────────────────────────────────────────────────

    def get_recent_messages(
        self, session: Session, session_id: str, limit: int
    ) -> List[ChatMessage]:
        """返回最近 limit 条消息，结果按时间升序"""
        subq = (
            session.query(ChatMessage.id)
            .filter_by(session_id=session_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(limit)
            .subquery()
        )
        return (
            session.query(ChatMessage)
            .filter(ChatMessage.id.in_(subq))
            .order_by(ChatMessage.created_at.asc())
            .all()
        )

    def save_message(
        self, session: Session, session_id: str, role: str, content: str
    ) -> ChatMessage:
        msg = ChatMessage(session_id=session_id, role=role, content=content)
        session.add(msg)
        session.flush()
        return msg
