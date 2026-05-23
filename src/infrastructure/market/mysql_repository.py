import logging
from datetime import datetime
from typing import List, Dict

from src.db.engine import get_db_session
from src.db.models.market import MarketIndexSnapshot

logger = logging.getLogger(__name__)


class MarketIndexRepository:

    def save_snapshot(self, rows: List[Dict]) -> int:
        """批量写入指数快照，返回写入条数"""
        if not rows:
            return 0
        try:
            with get_db_session() as db:
                for r in rows:
                    db.add(MarketIndexSnapshot(
                        index_code=r["index_code"],
                        index_name=r["index_name"],
                        current=r["current"],
                        change_val=r.get("change_val", 0),
                        pct_change=r.get("pct_change", 0),
                        volume=r.get("volume"),
                        amount=r.get("amount"),
                    ))
            return len(rows)
        except Exception as e:
            logger.error(f"save_snapshot 失败: {e}")
            return 0

    def get_latest(self) -> List[Dict]:
        """查最新一批快照（按 created_at 最大的那次写入）"""
        try:
            with get_db_session() as db:
                from sqlalchemy import func as sqlfunc
                latest_time = db.query(sqlfunc.max(MarketIndexSnapshot.created_at)).scalar()
                if not latest_time:
                    return []
                rows = (
                    db.query(MarketIndexSnapshot)
                    .filter(MarketIndexSnapshot.created_at >= latest_time)
                    .all()
                )
                return [self._to_dict(r) for r in rows]
        except Exception as e:
            logger.error(f"get_latest indices 失败: {e}")
            return []

    @staticmethod
    def _to_dict(r: MarketIndexSnapshot) -> Dict:
        return {
            "index_code": r.index_code,
            "index_name": r.index_name,
            "current":    float(r.current),
            "change_val": float(r.change_val),
            "pct_change": float(r.pct_change),
            "volume":     r.volume,
            "amount":     float(r.amount) if r.amount else None,
            "created_at": r.created_at.strftime("%Y-%m-%d %H:%M:%S") if r.created_at else None,
        }
