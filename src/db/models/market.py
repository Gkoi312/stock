from sqlalchemy import JSON, Column, Enum as SAEnum, ForeignKey, Integer, String, Numeric, BigInteger, Text, DateTime, SmallInteger, func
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


class NewsSentimentAnalysis(Base):
    """新闻情感分析主表，每条 hot_news 对应一条分析结果"""
    __tablename__ = "news_sentiment_analysis"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    news_id         = Column(Integer, ForeignKey("hot_news.id", ondelete="CASCADE"), nullable=False, unique=True)
    sentiment_label = Column(SAEnum("positive", "negative", "neutral"), nullable=False)
    sentiment_score = Column(Numeric(5, 4), nullable=False, comment="模型置信度 0~1")
    sentiment_value = Column(Numeric(5, 4), nullable=False, comment="量化值 [-1,+1]，正面为正，负面为负")
    event_type      = Column(String(50), nullable=True, comment="UIE抽取的事件类型，如 业绩/政策/事故/涨跌")
    event_entities  = Column(JSON, nullable=True, comment="UIE抽取的实体，如 {公司, 地点, 涨跌幅}")
    impact_level    = Column(SmallInteger, nullable=True, comment="影响等级 1~5，由 LLM 估算")
    model_version   = Column(String(30), nullable=False, default="skep_ernie_1.0_large_ch")
    created_at      = Column(DateTime, server_default=func.now())


class NewsSentimentSector(Base):
    """新闻情感与板块的关联表"""
    __tablename__ = "news_sentiment_sector"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    sentiment_id = Column(Integer, ForeignKey("news_sentiment_analysis.id", ondelete="CASCADE"), nullable=False)
    sector_num   = Column(Integer, ForeignKey("sectors.sector_num", ondelete="CASCADE"), nullable=False)
    sector_name  = Column(String(100), nullable=False)
    relevance    = Column(Numeric(4, 3), nullable=True, comment="相关度 0~1，由 LLM 语义匹配给出")
    created_at   = Column(DateTime, server_default=func.now())
