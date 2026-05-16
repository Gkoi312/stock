from sqlalchemy import Column, DateTime, ForeignKey, Integer, SmallInteger, String, Text, func
from sqlalchemy.orm import relationship
from .base import Base


class BlogSource(Base):
    __tablename__ = "blog_sources"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    name        = Column(String(100), nullable=False)
    url         = Column(String(500), nullable=False, unique=True)
    platform    = Column(String(50),  nullable=False, default="其他")
    is_active   = Column(SmallInteger, nullable=False, default=1)
    created_at  = Column(DateTime, server_default=func.now())
    # 以下字段需执行 patch_missing_tables.sql 后才存在
    last_error    = Column(String(500))
    last_error_at = Column(DateTime)

    posts = relationship("BlogPost", back_populates="source", cascade="all, delete-orphan")


class BlogPost(Base):
    __tablename__ = "blog_posts"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    source_id       = Column(Integer, ForeignKey("blog_sources.id"), nullable=False)
    blogger_name    = Column(String(100))
    post_id         = Column(String(255), nullable=False)
    content         = Column(Text)
    opinion_summary = Column(Text)
    ai_content      = Column(Text)
    # 0未分析 1分析中 2分析完成 3分析失败 4待发邮件 5邮件成功 6邮件失败
    analysis_status = Column(SmallInteger, nullable=False, default=0)
    post_date       = Column(DateTime)
    fetched_at      = Column(DateTime, nullable=False, server_default=func.now())

    source = relationship("BlogSource", back_populates="posts")
