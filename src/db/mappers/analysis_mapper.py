from datetime import datetime, timedelta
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

    def get_latest_by_signal(
        self,
        session: Session,
        signal: str,
        limit: int = 20,
    ) -> List[AnalysisResult]:
        """每只股票取最新一条，按指定信号过滤（如 STRONG_BUY / BUY / SELL）。"""
        subq = (
            session.query(
                AnalysisResult.stock_code,
                func.max(AnalysisResult.timestamp).label("max_ts"),
            )
            .filter(AnalysisResult.signal == signal)
            .group_by(AnalysisResult.stock_code)
            .subquery()
        )
        return (
            session.query(AnalysisResult)
            .join(subq, (AnalysisResult.stock_code == subq.c.stock_code)
                      & (AnalysisResult.timestamp == subq.c.max_ts))
            .filter(AnalysisResult.signal == signal)
            .order_by(AnalysisResult.tech_score.desc())
            .limit(limit)
            .all()
        )

    def get_top_by_score(
        self,
        session: Session,
        limit: int = 20,
        signal_filter: Optional[str] = None,
    ) -> List[AnalysisResult]:
        """每只股票取最新一条，按 tech_score 降序排列，可选按信号过滤。"""
        subq = (
            session.query(
                AnalysisResult.stock_code,
                func.max(AnalysisResult.timestamp).label("max_ts"),
            )
            .group_by(AnalysisResult.stock_code)
            .subquery()
        )
        q = (
            session.query(AnalysisResult)
            .join(subq, (AnalysisResult.stock_code == subq.c.stock_code)
                      & (AnalysisResult.timestamp == subq.c.max_ts))
        )
        if signal_filter:
            q = q.filter(AnalysisResult.signal == signal_filter)
        return q.order_by(AnalysisResult.tech_score.desc()).limit(limit).all()

    # ── SignalHistory ─────────────────────────────────────────────────────

    def insert_signal(self, session: Session, signal: SignalHistory) -> SignalHistory:
        session.add(signal)
        session.flush()
        return signal
