from sqlalchemy import Column, Date, DateTime, Integer, String, func
from .base import Base


class AiDailyPick(Base):
    __tablename__ = "ai_daily_picks"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    pick_date   = Column(Date, nullable=False)
    stock_code  = Column(String(20), nullable=False)
    stock_name  = Column(String(100), nullable=False)
    reason      = Column(String(50), nullable=False)
    sources     = Column(String(50))
    created_at  = Column(DateTime, nullable=False, server_default=func.now())
