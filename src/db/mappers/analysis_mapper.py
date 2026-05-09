from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from src.db.models.analysis import AnalysisResult, SignalHistory


class AnalysisMapper:

    def insert(self, session: Session, record: AnalysisResult) -> AnalysisResult:
        session.add(record)
        session.flush()
        return record

    def insert_batch(self, session: Session, records: List[AnalysisResult]):
        session.add_all(records)
        session.flush()

    def get_latest_by_code(self, session: Session, stock_code: str) -> Optional[AnalysisResult]:
        return (
            session.query(AnalysisResult)
            .filter_by(stock_code=stock_code)
            .order_by(AnalysisResult.timestamp.desc())
            .first()
        )

    def get_recent(self, session: Session, stock_code: str = None, limit: int = 10) -> List[AnalysisResult]:
        q = session.query(AnalysisResult)
        if stock_code:
            q = q.filter_by(stock_code=stock_code)
        return q.order_by(AnalysisResult.timestamp.desc()).limit(limit).all()

    def get_latest_per_stock(self, session: Session, stock_codes: List[str]) -> List[AnalysisResult]:
        """每只股票取最新一条"""
        subq = (
            session.query(
                AnalysisResult.stock_code,
                func.max(AnalysisResult.timestamp).label("max_ts"),
            )
            .filter(AnalysisResult.stock_code.in_(stock_codes))
            .group_by(AnalysisResult.stock_code)
            .subquery()
        )
        return (
            session.query(AnalysisResult)
            .join(subq, (AnalysisResult.stock_code == subq.c.stock_code)
                      & (AnalysisResult.timestamp == subq.c.max_ts))
            .all()
        )

    # ── SignalHistory ─────────────────────────────────────────────────────

    def insert_signal(self, session: Session, signal: SignalHistory) -> SignalHistory:
        session.add(signal)
        session.flush()
        return signal
