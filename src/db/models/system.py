from sqlalchemy import Column, DateTime, Integer, String, Text, TIMESTAMP, func
from .base import Base


class SystemLog(Base):
    __tablename__ = "system_logs"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    log_time   = Column(DateTime, nullable=False)
    level      = Column(String(10))
    module     = Column(String(50))
    message    = Column(Text)
    created_at = Column(TIMESTAMP, server_default=func.now())
