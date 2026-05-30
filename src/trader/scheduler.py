import logging
import threading

from apscheduler.schedulers.background import BackgroundScheduler

from src.database import MySQLDatabase

logger = logging.getLogger(__name__)


class TraderScheduler:
    """每个工作日 19:00 触发交易员 Agent，生成次日交易计划。"""

    def __init__(self, db: MySQLDatabase):
        self._db = db

    def start_in_thread(self):
        from src.trader.agent import run_daily_plan

        scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
        scheduler.add_job(
            func=lambda: run_daily_plan(self._db),
            trigger="cron",
            hour=19,
            minute=0,
            day_of_week="mon-fri",
            id="trader_daily_plan",
            name="交易员日计划",
            misfire_grace_time=300,   # 允许延迟 5 分钟内补发
        )
        scheduler.start()
        logger.info("TraderScheduler 已启动，每个工作日 19:00 执行次日交易计划")
