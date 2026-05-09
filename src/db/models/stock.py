from sqlalchemy import BigInteger, Boolean, Column, Date, Enum, Integer, Numeric, String, TIMESTAMP, func
from .base import Base


class TechnicalIndicator(Base):
    __tablename__ = "technical_indicators"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    stock_code = Column(String(20), nullable=False)
    calc_date  = Column(Date, nullable=False)

    open   = Column(Numeric(10, 2))
    high   = Column(Numeric(10, 2))
    low    = Column(Numeric(10, 2))
    close  = Column(Numeric(10, 2))
    volume = Column(BigInteger)

    ma5  = Column(Numeric(10, 2))
    ma10 = Column(Numeric(10, 2))
    ma20 = Column(Numeric(10, 2))
    ma60 = Column(Numeric(10, 2))

    rsi         = Column(Numeric(10, 2))
    macd        = Column(Numeric(10, 4))
    macd_signal = Column(Numeric(10, 4))
    macd_hist   = Column(Numeric(10, 4))

    boll_upper  = Column(Numeric(10, 2))
    boll_middle = Column(Numeric(10, 2))
    boll_lower  = Column(Numeric(10, 2))
    atr         = Column(Numeric(10, 4))

    created_at = Column(TIMESTAMP, server_default=func.now())


class MonitoredStock(Base):
    __tablename__ = "monitored_stocks"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    stock_code = Column(String(10), nullable=False, unique=True)
    stock_name = Column(String(50))
    status     = Column(Enum("active", "inactive"), nullable=False, default="active")
    created_at = Column(TIMESTAMP, server_default=func.now())
    updated_at = Column(TIMESTAMP, server_default=func.now(), onupdate=func.now())


class StockDailyData(Base):
    __tablename__ = "stock_daily_data"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    stock_code  = Column(String(10), nullable=False)
    trade_date  = Column(Date, nullable=False)
    open_price  = Column(Numeric(10, 2))
    high_price  = Column(Numeric(10, 2))
    low_price   = Column(Numeric(10, 2))
    close_price = Column(Numeric(10, 2))
    volume      = Column(BigInteger)
    amount      = Column(Numeric(15, 2))
    created_at  = Column(TIMESTAMP, server_default=func.now())
