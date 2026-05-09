from sqlalchemy import Column, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, TIMESTAMP, func
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import relationship
from .base import Base


class IndividualStockAiAnalysis(Base):
    __tablename__ = "individual_stock_ai_analysis"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    stock_code     = Column(String(20), nullable=False, comment="股票代码")
    stock_name     = Column(String(50), nullable=False, comment="股票名称")
    price          = Column(Numeric(10, 2), comment="当前价格")
    recommendation = Column(Enum("买入", "观望", "卖出"), nullable=False, comment="建议")
    tp             = Column(Numeric(10, 2), comment="止盈位")
    sl             = Column(Numeric(10, 2), comment="止损位")
    reason         = Column(Text, comment="理由")
    created_at     = Column(TIMESTAMP, nullable=False, server_default=func.now())
    detail_id      = Column(Integer, unique=True)

    detail = relationship(
        "IndividualStockAiAnalysisDetail",
        foreign_keys="IndividualStockAiAnalysisDetail.analysis_id",
        back_populates="analysis",
        uselist=False,
    )


class IndividualStockAiAnalysisDetail(Base):
    __tablename__ = "individual_stock_ai_analysis_detail"

    detail_id      = Column(Integer, primary_key=True, autoincrement=True, comment="详情ID")
    analysis_id    = Column(Integer, ForeignKey("individual_stock_ai_analysis.id"), unique=True, nullable=False, comment="关联主表 id")
    stock_code     = Column(String(20), nullable=False, comment="股票代码")
    news_summary   = Column(Text, comment="新闻分析")
    technical_view = Column(MEDIUMTEXT, comment="技术面分析")
    judge_report   = Column(Text, comment="裁判最终结论")
    created_at     = Column(TIMESTAMP, nullable=False, server_default=func.now())

    analysis = relationship(
        "IndividualStockAiAnalysis",
        foreign_keys=[analysis_id],
        back_populates="detail",
    )


# ── 以下两张表尚未在 DB 建立，需先执行 patch_missing_tables.sql ──

class MarketAnalysisReport(Base):
    __tablename__ = "market_analysis_reports"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    market_summary = Column(Text, nullable=False)
    hot_topics     = Column(Text)   # JSON 存储
    bad_topics     = Column(Text)
    created_at     = Column(TIMESTAMP, server_default=func.now())

    stock_details = relationship("StockAnalysisDetail", back_populates="report", cascade="all, delete-orphan")


class StockAnalysisDetail(Base):
    __tablename__ = "stock_analysis_details"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    report_id      = Column(Integer, ForeignKey("market_analysis_reports.id", ondelete="CASCADE"), nullable=False)
    stock_code     = Column(String(20), nullable=False)
    stock_name     = Column(String(50), nullable=False)
    price          = Column(Numeric(10, 2))
    recommendation = Column(Enum("买入", "观望", "卖出"), nullable=False)
    tp             = Column(Numeric(10, 2))
    sl             = Column(Numeric(10, 2))
    reason         = Column(Text)

    report = relationship("MarketAnalysisReport", back_populates="stock_details")
