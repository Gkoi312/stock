from sqlalchemy import Column, Integer, String, Numeric, BigInteger, Text, DateTime, SmallInteger, func
from .base import Base


class MarketIndexSnapshot(Base):
    __tablename__ = "market_index_snapshot"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    index_code  = Column(String(20), nullable=False)
    index_name  = Column(String(50), nullable=False)
    current     = Column(Numeric(12, 2), nullable=False)
    change_val  = Column(Numeric(10, 2), nullable=False, default=0)
    pct_change  = Column(Numeric(6, 3), nullable=False, default=0)
    volume      = Column(BigInteger, nullable=True)
    amount      = Column(Numeric(20, 2), nullable=True)
    created_at  = Column(DateTime, server_default=func.now())


class HotNews(Base):
    __tablename__ = "hot_news"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    source      = Column(String(50), nullable=False)
    title       = Column(String(500), nullable=False)
    content     = Column(Text, nullable=True)
    pub_time    = Column(DateTime, nullable=True)
    is_hot      = Column(SmallInteger, nullable=False, default=0)
    created_at  = Column(DateTime, server_default=func.now())
