from datetime import date
from typing import List

from sqlalchemy.orm import Session

from src.db.models.daily_pick import AiDailyPick


class DailyPickMapper:

    def save_picks(self, session: Session, pick_date: date, picks: List[dict]):
        """
        覆盖写入当日荐股（先删今日旧记录再插入）。
        picks 每条格式：{stock_code, stock_name, reason, sources}
        """
        session.query(AiDailyPick).filter_by(pick_date=pick_date).delete()
        for p in picks:
            session.add(AiDailyPick(
                pick_date=pick_date,
                stock_code=p["stock_code"],
                stock_name=p["stock_name"],
                reason=p["reason"],
                sources=p.get("sources", ""),
            ))

    def get_by_date(self, session: Session, pick_date: date) -> List[AiDailyPick]:
        return (
            session.query(AiDailyPick)
            .filter_by(pick_date=pick_date)
            .order_by(AiDailyPick.id.asc())
            .all()
        )

    def get_recent(self, session: Session, days: int = 7) -> List[AiDailyPick]:
        from datetime import timedelta
        since = date.today() - timedelta(days=days)
        return (
            session.query(AiDailyPick)
            .filter(AiDailyPick.pick_date >= since)
            .order_by(AiDailyPick.pick_date.desc(), AiDailyPick.id.asc())
            .all()
        )
