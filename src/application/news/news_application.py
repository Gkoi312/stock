import logging
from datetime import datetime
from typing import List, Dict, Optional

import akshare as ak

from src.domain.news.entities import NewsItem
from src.domain.news.repository import INewsRepository
from src.infrastructure.news.mysql_repository import MySQLNewsRepository

logger = logging.getLogger(__name__)


def _fetch_cls_all(limit: int) -> List[NewsItem]:
    """直接拉财联社全量电报，不做关键词过滤"""
    df = ak.stock_info_global_cls()
    if df is None or df.empty:
        return []
    items = []
    for _, row in df.head(limit).iterrows():
        date_str = str(row.get("发布日期", "")).strip()
        time_str = str(row.get("发布时间", "")).strip()
        title    = str(row.get("标题", "")).strip()
        content  = str(row.get("内容", "")).strip()[:200] or None
        if not title:
            continue
        pub_time: Optional[datetime] = None
        if date_str:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    pub_time = datetime.strptime(f"{date_str} {time_str}"[:19], fmt)
                    break
                except ValueError:
                    continue
        items.append(NewsItem(source="财联社", title=title, content=content, pub_time=pub_time))
    return items


class NewsApplication:

    def __init__(self, repo: INewsRepository):
        self._repo = repo

    def fetch_and_save(self, limit: int = 30) -> int:
        """拉财联社全量电报 → 存库 → 清理旧数据，返回写入条数"""
        try:
            items = _fetch_cls_all(limit)
        except Exception as e:
            logger.error(f"财联社新闻拉取失败: {e}")
            return 0
        saved = self._repo.save_batch(items)
        self._repo.clear_old(keep_hours=48)
        logger.info(f"热点新闻写库: {saved} 条")
        return saved

    def get_recent(self, limit: int = 20) -> List[Dict]:
        """查最近新闻，不足 5 条时先补充一次"""
        items = self._repo.get_recent(limit=limit, hours=12)
        if len(items) < 5:
            self.fetch_and_save(limit=limit)
            items = self._repo.get_recent(limit=limit, hours=12)
        return [self._to_dict(i) for i in items]

    @staticmethod
    def _to_dict(item: NewsItem) -> Dict:
        return {
            "id":         item.id,
            "source":     item.source,
            "title":      item.title,
            "content":    item.content,
            "pub_time":   item.pub_time.strftime("%H:%M") if item.pub_time else "",
            "is_hot":     item.is_hot,
            "created_at": item.created_at.strftime("%Y-%m-%d %H:%M:%S") if item.created_at else None,
        }


# 单例，供 scheduler 和 app.py 直接 import
news_app = NewsApplication(repo=MySQLNewsRepository())
