from sqlalchemy import Boolean, Column, DateTime, Integer, Numeric, String, Text, TIMESTAMP, func
from sqlalchemy.dialects.mysql import JSON
from .base import Base


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    timestamp  = Column(DateTime, nullable=False)
    stock_code = Column(String(10), nullable=False)
    stock_name = Column(String(50), nullable=False)
    price      = Column(Numeric(10, 2))
    change_pct = Column(Numeric(6, 2))
    tech_score = Column(Numeric(5, 1))
    # 数据库列名为 signall（历史遗留拼写），Python 侧用 signal 访问
    signal          = Column("signall", String(20))
    position        = Column(String(50))
    risk_level      = Column(String(10))
    indicators_json = Column(JSON)
    created_at      = Column(TIMESTAMP, server_default=func.now())


class SignalHistory(Base):
    __tablename__ = "signals_history"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    timestamp       = Column(DateTime, nullable=False)
    stock_code      = Column(String(10), nullable=False)
    signal_type     = Column(String(20))
    signal_strength = Column(String(10))   # 数据库实际为 varchar(10)
    price           = Column(Numeric(10, 2))
    reason          = Column(Text)
    notified        = Column(Boolean, default=False)
    created_at      = Column(TIMESTAMP, server_default=func.now())
