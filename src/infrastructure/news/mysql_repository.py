import logging
from datetime import datetime, timedelta
from typing import List

from src.db.engine import get_db_session
from src.db.models.market import HotNews
from src.domain.news.entities import NewsItem
from src.domain.news.repository import INewsRepository

logger = logging.getLogger(__name__)


class MySQLNewsRepository(INewsRepository):

    def save_batch(self, items: List[NewsItem]) -> int:
        if not items:
            return 0
        try:
            with get_db_session() as db:
                for item in items:
                    db.add(HotNews(
                        source=item.source,
                        title=item.title,
                        content=item.content,
                        pub_time=item.pub_time,
                        is_hot=1 if item.is_hot else 0,
                    ))
            return len(items)
        except Exception as e:
            logger.error(f"save_batch 失败: {e}")
            return 0

    def get_recent(self, limit: int = 20, hours: int = 24) -> List[NewsItem]:
        try:
            with get_db_session() as db:
                since = datetime.now() - timedelta(hours=hours)
                rows = (
                    db.query(HotNews)
                    .filter(HotNews.created_at >= since)
                    .order_by(HotNews.created_at.desc())
                    .limit(limit)
                    .all()
                )
                return [self._to_entity(r) for r in rows]
        except Exception as e:
            logger.error(f"get_recent 失败: {e}")
            return []

    def clear_old(self, keep_hours: int = 48) -> int:
        try:
            with get_db_session() as db:
                cutoff = datetime.now() - timedelta(hours=keep_hours)
                return db.query(HotNews).filter(HotNews.created_at < cutoff).delete()
        except Exception as e:
            logger.error(f"clear_old 失败: {e}")
            return 0

    @staticmethod
    def _to_entity(r: HotNews) -> NewsItem:
        return NewsItem(
            id=r.id,
            source=r.source,
            title=r.title,
            content=r.content,
            pub_time=r.pub_time,
            is_hot=bool(r.is_hot),
            created_at=r.created_at,
        )
