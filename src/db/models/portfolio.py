from sqlalchemy import Column, Integer, String, Date, Numeric, DateTime, func
from .base import Base


class UserPortfolio(Base):
    __tablename__ = "user_portfolio"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    user_id         = Column(Integer, nullable=False, index=True)
    account_id      = Column(String(32), nullable=False, unique=True)
    account_name    = Column(String(64))
    available_funds = Column(Numeric(15, 2), nullable=False, default=0)
    created_at      = Column(DateTime, server_default=func.now())
    updated_at      = Column(DateTime, server_default=func.now(), onupdate=func.now())


class PortfolioHolding(Base):
    __tablename__ = "portfolio_holdings"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    account_id    = Column(String(32), nullable=False, index=True)
    stock_code    = Column(String(6), nullable=False)
    stock_name    = Column(String(32), nullable=False)
    cost_price    = Column(Numeric(10, 4), nullable=False)
    quantity      = Column(Integer, nullable=False)
    purchase_date = Column(Date, nullable=False)
    created_at    = Column(DateTime, server_default=func.now())
    updated_at    = Column(DateTime, server_default=func.now(), onupdate=func.now())
