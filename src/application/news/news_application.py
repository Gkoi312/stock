import logging
from datetime import datetime
from typing import List, Dict, Optional

import akshare as ak

from src.domain.news.entities import NewsItem
from src.domain.news.repository import INewsRepository
from src.infrastructure.news.mysql_repository import MySQLNewsRepository

logger = logging.getLogger(__name__)


def _parse_cls_df(df, limit: int) -> List[NewsItem]:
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


def _fetch_cls_all(limit: int) -> List[NewsItem]:
    """拉取市场新闻：优先 stock_info_global_cls → 降级 stock_news_em"""
    # 尝试财联社全量电报
    try:
        df = ak.stock_info_global_cls()
        if df is not None and not df.empty:
            return _parse_cls_df(df, limit)
    except Exception as e:
        logger.warning(f"stock_info_global_cls 失败，降级 stock_news_em: {e}")

    # 降级：东方财富 A 股新闻
    try:
        df = ak.stock_news_em(symbol="A股")
        if df is None or df.empty:
            return []
        items = []
        for _, row in df.head(limit).iterrows():
            title   = str(row.get("新闻标题", "")).strip()
            content = str(row.get("新闻内容", "")).strip()[:200] or None
            time_s  = str(row.get("发布时间", "")).strip()
            if not title:
                continue
            pub_time = None
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    pub_time = datetime.strptime(time_s[:19], fmt)
                    break
                except ValueError:
                    continue
            items.append(NewsItem(source="东方财富", title=title, content=content, pub_time=pub_time))
        return items
    except Exception as e:
        logger.error(f"stock_news_em 也失败: {e}")
        return []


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
