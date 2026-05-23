import logging
from datetime import date, timedelta
from typing import List

from src.db.engine import get_db_session
from src.db.models.daily_pick import AiDailyPick
from src.domain.daily_pick.entities import DailyPick
from src.domain.daily_pick.repository import IDailyPickRepository

logger = logging.getLogger(__name__)


class MySQLDailyPickRepository(IDailyPickRepository):

    def get_by_date(self, pick_date: date) -> List[DailyPick]:
        try:
            with get_db_session() as db:
                rows = (
                    db.query(AiDailyPick)
                    .filter_by(pick_date=pick_date)
                    .order_by(AiDailyPick.id.asc())
                    .all()
                )
                return [self._to_entity(r) for r in rows]
        except Exception as e:
            logger.error(f"get_by_date 失败: {e}")
            return []

    def get_recent(self, days: int = 7) -> List[DailyPick]:
        try:
            with get_db_session() as db:
                since = date.today() - timedelta(days=days)
                rows = (
                    db.query(AiDailyPick)
                    .filter(AiDailyPick.pick_date >= since)
                    .order_by(AiDailyPick.pick_date.desc(), AiDailyPick.id.asc())
                    .all()
                )
                return [self._to_entity(r) for r in rows]
        except Exception as e:
            logger.error(f"get_recent 失败: {e}")
            return []

    def save_picks(self, pick_date: date, picks: List[DailyPick]) -> None:
        try:
            with get_db_session() as db:
                db.query(AiDailyPick).filter_by(pick_date=pick_date).delete()
                for p in picks:
                    db.add(AiDailyPick(
                        pick_date=pick_date,
                        stock_code=p.stock_code,
                        stock_name=p.stock_name,
                        reason=p.reason,
                        sources=p.sources or "",
                    ))
        except Exception as e:
            logger.error(f"save_picks 失败: {e}")

    @staticmethod
    def _to_entity(r: AiDailyPick) -> DailyPick:
        return DailyPick(
            id=r.id,
            stock_code=r.stock_code,
            stock_name=r.stock_name,
            reason=r.reason,
            pick_date=r.pick_date,
            sources=r.sources,
            created_at=r.created_at,
        )
