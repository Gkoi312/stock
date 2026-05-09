"""
博主分析服务入口，独立于 app.py 运行。
启动方式：python blog_server.py
"""
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

from config.mysql_config import MYSQL_CONFIG
from src.database import MySQLDatabase
from src.db import init_engine
from src.blogs.analysis_service import BlogAnalysisService

logger = logging.getLogger(__name__)


def main():
    init_engine(MYSQL_CONFIG)  # mapper 依赖 SQLAlchemy session
    db = MySQLDatabase(MYSQL_CONFIG)
    service = BlogAnalysisService(db)
    try:
        service.start()
    except KeyboardInterrupt:
        logger.info("收到中断信号，正在停止...")
        service.stop()
    finally:
        db.disconnect()


if __name__ == "__main__":
    main()
