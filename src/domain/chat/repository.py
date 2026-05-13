from abc import ABC, abstractmethod
from typing import Optional

from src.domain.chat.entities import ChatSession


class IChatRepository(ABC):
    """
    仓储接口 — Domain 层定义契约，Infrastructure 层实现。
    Application 层只依赖此接口，不依赖任何 DB/ORM 细节。
    """

    @abstractmethod
    def load(self, session_id: str, user_id: int) -> Optional[ChatSession]:
        """加载聚合根，不存在或无权限时返回 None"""

    @abstractmethod
    def create(self, session_id: str, user_id: int) -> ChatSession:
        """新建并持久化一个空 session，返回聚合根"""

    @abstractmethod
    def save(self, session: ChatSession) -> None:
        """持久化聚合根的变更（新消息、字段更新）"""

    @abstractmethod
    def delete(self, session_id: str, user_id: int) -> bool:
        """删除 session 及其所有消息，返回是否成功"""

    @abstractmethod
    def list_by_user(self, user_id: int) -> list[ChatSession]:
        """返回用户的所有 session（不含消息内容）"""
