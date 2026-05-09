from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import relationship
from .base import Base


class Sector(Base):
    __tablename__ = "sectors"

    sector_num  = Column(Integer, primary_key=True, autoincrement=True, comment="板块自增编号")
    sector_name = Column(String(100), nullable=False, comment="板块名称")
    sector_code = Column(String(20),  unique=True, comment="东方财富板块代码，如 BK0428")
    description = Column(String(500), comment="板块简介")
    created_at  = Column(DateTime, server_default=func.now())
    updated_at  = Column(DateTime, server_default=func.now(), onupdate=func.now())

    stocks = relationship("StockSectorMapping", back_populates="sector")


class StockSectorMapping(Base):
    __tablename__ = "stock_sector_mapping"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    sector_num = Column(Integer, ForeignKey("sectors.sector_num", onupdate="CASCADE", ondelete="SET NULL"), nullable=True)
    sector_name    = Column(String(100), nullable=False, comment="行业/板块名称")
    sector_code    = Column(String(20),  nullable=False, comment="行业/板块代码")
    stock_code     = Column(String(20),  nullable=False, comment="股票代码")
    stock_name     = Column(String(100), nullable=False, comment="股票名称")
    is_core_member = Column(Boolean, default=False, comment="是否为核心权重股")
    created_at     = Column(DateTime, server_default=func.now())
    updated_at     = Column(DateTime, server_default=func.now(), onupdate=func.now())

    sector = relationship("Sector", back_populates="stocks")
