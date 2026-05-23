from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, func
from .base import Base


class BlogBullishStock(Base):
    __tablename__ = "blog_bullish_stocks"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    post_id      = Column(Integer, nullable=False)
    blogger_name = Column(String(100), nullable=False)
    stock_code   = Column(String(20), nullable=False)
    stock_name   = Column(String(100), nullable=False)
    date         = Column(Date, nullable=False)
    reason       = Column(String(200))
    created_at   = Column(DateTime, nullable=False, server_default=func.now())
