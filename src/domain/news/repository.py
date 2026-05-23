from abc import ABC, abstractmethod
from typing import List

from src.domain.news.entities import NewsItem


class INewsRepository(ABC):

    @abstractmethod
    def save_batch(self, items: List[NewsItem]) -> int:
        """批量保存新闻，返回写入条数"""
        pass

    @abstractmethod
    def get_recent(self, limit: int, hours: int) -> List[NewsItem]:
        """查最近 hours 小时内的新闻"""
        pass

    @abstractmethod
    def clear_old(self, keep_hours: int) -> int:
        """清理 keep_hours 小时前的旧新闻"""
        pass
