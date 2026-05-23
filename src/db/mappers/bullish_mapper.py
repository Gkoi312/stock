from datetime import date
from typing import List

from sqlalchemy.orm import Session

from src.db.models.blog_bullish import BlogBullishStock


class BullishStockMapper:

    def batch_insert(self, session: Session, records: List[dict]):
        """
        批量插入博主看好股票记录。
        records 每条格式：
          {post_id, blogger_name, stock_code, stock_name, date, reason}
        """
        for r in records:
            session.add(BlogBullishStock(
                post_id=r["post_id"],
                blogger_name=r["blogger_name"],
                stock_code=r["stock_code"],
                stock_name=r["stock_name"],
                date=r["date"],
                reason=r.get("reason", ""),
            ))

    def get_by_post_id(self, session: Session, post_id: int) -> List[BlogBullishStock]:
        return session.query(BlogBullishStock).filter_by(post_id=post_id).all()

    def get_by_date(self, session: Session, target_date: date) -> List[BlogBullishStock]:
        return (
            session.query(BlogBullishStock)
            .filter(BlogBullishStock.date == target_date)
            .order_by(BlogBullishStock.created_at.desc())
            .all()
        )
