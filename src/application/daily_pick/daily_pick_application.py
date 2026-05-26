from datetime import date
from typing import List, Dict

from src.domain.daily_pick.repository import IDailyPickRepository
from src.infrastructure.daily_pick.mysql_repository import MySQLDailyPickRepository


class DailyPickApplication:

    def __init__(self, repo: IDailyPickRepository):
        self._repo = repo

    def get_latest(self) -> List[Dict]:
        """取最近一个有数据的交易日的荐股"""
        picks = self._repo.get_recent(days=30)
        if not picks:
            return []
        latest_date = picks[0].pick_date
        return [self._to_dict(p) for p in picks if p.pick_date == latest_date]

    def get_recent(self, days: int = 1) -> List[Dict]:
        picks = self._repo.get_recent(days=days)
        return [self._to_dict(p) for p in picks]

    def get_by_date(self, pick_date: date) -> List[Dict]:
        picks = self._repo.get_by_date(pick_date)
        return [self._to_dict(p) for p in picks]

    @staticmethod
    def _to_dict(p) -> Dict:
        return {
            "stock_code": p.stock_code,
            "stock_name": p.stock_name,
            "reason":     p.reason,
            "sources":    p.sources,
            "pick_date":  p.pick_date.isoformat(),
        }


daily_pick_app = DailyPickApplication(repo=MySQLDailyPickRepository())
