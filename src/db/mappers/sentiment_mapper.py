from datetime import datetime, timedelta
from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.db.models.market import HotNews, NewsSentimentAnalysis, NewsSentimentSector


class SentimentMapper:

    def insert_analysis(self, session: Session, obj: NewsSentimentAnalysis) -> NewsSentimentAnalysis:
        session.add(obj)
        session.flush()
        return obj

    def insert_sector_links(self, session: Session, links: List[NewsSentimentSector]) -> None:
        session.add_all(links)
        session.flush()

    def get_by_news_id(self, session: Session, news_id: int) -> Optional[NewsSentimentAnalysis]:
        return session.query(NewsSentimentAnalysis).filter_by(news_id=news_id).first()

    def get_unprocessed_news(self, session: Session, limit: int = 50) -> List[HotNews]:
        """返回尚未做过情感分析的 hot_news 记录"""
        processed_ids = session.query(NewsSentimentAnalysis.news_id)
        return (
            session.query(HotNews)
            .filter(HotNews.id.notin_(processed_ids))
            .order_by(HotNews.created_at.desc())
            .limit(limit)
            .all()
        )

    def get_sector_sentiment_factor(
        self, session: Session, sector_num: int, days: int = 7
    ) -> Optional[float]:
        """聚合近 N 天某板块关联新闻的情感均值，作为板块情感因子"""
        since = datetime.utcnow() - timedelta(days=days)
        result = (
            session.query(func.avg(NewsSentimentAnalysis.sentiment_value))
            .join(NewsSentimentSector, NewsSentimentSector.sentiment_id == NewsSentimentAnalysis.id)
            .filter(
                NewsSentimentSector.sector_num == sector_num,
                NewsSentimentAnalysis.created_at >= since,
            )
            .scalar()
        )
        return float(result) if result is not None else None

    def get_recent_by_sector(
        self, session: Session, sector_num: int, days: int = 7, limit: int = 20
    ) -> List[dict]:
        """返回某板块近 N 天的新闻情感记录，附带新闻标题"""
        since = datetime.utcnow() - timedelta(days=days)
        rows = (
            session.query(
                HotNews.title,
                HotNews.pub_time,
                NewsSentimentAnalysis.sentiment_label,
                NewsSentimentAnalysis.sentiment_value,
                NewsSentimentAnalysis.event_type,
            )
            .join(NewsSentimentAnalysis, NewsSentimentAnalysis.news_id == HotNews.id)
            .join(NewsSentimentSector, NewsSentimentSector.sentiment_id == NewsSentimentAnalysis.id)
            .filter(
                NewsSentimentSector.sector_num == sector_num,
                NewsSentimentAnalysis.created_at >= since,
            )
            .order_by(NewsSentimentAnalysis.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "title": r.title,
                "pub_time": r.pub_time,
                "sentiment_label": r.sentiment_label,
                "sentiment_value": float(r.sentiment_value),
                "event_type": r.event_type,
            }
            for r in rows
        ]
