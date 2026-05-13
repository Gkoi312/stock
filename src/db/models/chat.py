from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship
from .base import Base


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id          = Column(String(36), primary_key=True, comment="UUID")
    user_id     = Column(Integer, nullable=False)
    title       = Column(String(255), default="新对话")
    summary     = Column(Text, nullable=True, comment="历史对话压缩摘要")
    turn_count  = Column(Integer, nullable=False, default=0, comment="累计对话轮数")
    created_at  = Column(DateTime, server_default=func.now())
    updated_at  = Column(DateTime, server_default=func.now(), onupdate=func.now())

    messages = relationship("ChatMessage", back_populates="session", cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id         = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(String(36), ForeignKey("chat_sessions.id"), nullable=False)
    role       = Column(String(20), nullable=False)
    content    = Column(Text, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    session = relationship("ChatSession", back_populates="messages")
