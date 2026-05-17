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


def _init_phoenix():
    """启动 Phoenix 追踪（本地 UI: http://localhost:6006）"""
    try:
        import phoenix as px
        from phoenix.otel import register
        from openinference.instrumentation.langchain import LangChainInstrumentor
        px.launch_app()
        tracer_provider = register(project_name="blog-analysis")
        LangChainInstrumentor().instrument(tracer_provider=tracer_provider)
        logger.info("Phoenix 链路追踪已启动：http://localhost:6006")
    except Exception as e:
        logger.warning(f"Phoenix 初始化失败（不影响主流程）: {e}")


def main():
    _init_phoenix()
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
