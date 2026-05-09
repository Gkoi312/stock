from datetime import date
from typing import List, Optional
from sqlalchemy.orm import Session
from src.db.models.stock import TechnicalIndicator, MonitoredStock, StockDailyData


class StockMapper:

    # ── MonitoredStock ────────────────────────────────────────────────────

    def get_active_stocks(self, session: Session) -> List[MonitoredStock]:
        return session.query(MonitoredStock).filter_by(status="active").all()

    def get_stock_by_code(self, session: Session, stock_code: str) -> Optional[MonitoredStock]:
        return session.query(MonitoredStock).filter_by(stock_code=stock_code).first()

    def insert_monitored(self, session: Session, stock: MonitoredStock) -> MonitoredStock:
        session.add(stock)
        session.flush()
        return stock

    def update_status(self, session: Session, stock_code: str, status: str) -> int:
        return (
            session.query(MonitoredStock)
            .filter_by(stock_code=stock_code)
            .update({"status": status})
        )

    # ── TechnicalIndicator ────────────────────────────────────────────────

    def get_indicators(
        self, session: Session, stock_code: str, start_date: date, end_date: date
    ) -> List[TechnicalIndicator]:
        return (
            session.query(TechnicalIndicator)
            .filter(
                TechnicalIndicator.stock_code == stock_code,
                TechnicalIndicator.calc_date >= start_date,
                TechnicalIndicator.calc_date <= end_date,
            )
            .order_by(TechnicalIndicator.calc_date)
            .all()
        )

    def upsert_indicator(self, session: Session, indicator: TechnicalIndicator):
        """INSERT ... ON DUPLICATE KEY UPDATE 语义：先查再插或更新"""
        existing = (
            session.query(TechnicalIndicator)
            .filter_by(stock_code=indicator.stock_code, calc_date=indicator.calc_date)
            .first()
        )
        if existing:
            for col in ["open", "high", "low", "close", "volume",
                        "ma5", "ma10", "ma20", "ma60", "rsi",
                        "macd", "macd_signal", "macd_hist",
                        "boll_upper", "boll_middle", "boll_lower", "atr"]:
                setattr(existing, col, getattr(indicator, col))
        else:
            session.add(indicator)
        session.flush()

    # ── StockDailyData ────────────────────────────────────────────────────

    def get_daily_data(
        self, session: Session, stock_code: str, start_date: date, end_date: date
    ) -> List[StockDailyData]:
        return (
            session.query(StockDailyData)
            .filter(
                StockDailyData.stock_code == stock_code,
                StockDailyData.trade_date >= start_date,
                StockDailyData.trade_date <= end_date,
            )
            .order_by(StockDailyData.trade_date)
            .all()
        )
