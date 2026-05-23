"""
每日荐股定时调度器
每个交易日 08:00 自动触发 multi-agent 荐股流程。

启动方式：
    python -m src.agents.daily_pick.scheduler
或在 quant_server.py 中以独立线程启动：
    from src.agents.daily_pick.scheduler import DailyPickScheduler
    DailyPickScheduler().start_in_thread()
"""
import logging
import threading
import time
from datetime import datetime

import schedule

logger = logging.getLogger(__name__)


class DailyPickScheduler:

    def __init__(self):
        self.is_running = False

    # ── 核心任务 ────────────────────────────────────────────────

    def run_once(self):
        """执行一次荐股流程，可单独调用做测试"""
        logger.info("🚀 [DailyPickScheduler] 开始执行每日荐股...")
        try:
            from datetime import date
            from src.agents.daily_pick.graph import run_daily_pick
            from src.db.engine import get_db_session
            from src.db.mappers.daily_pick_mapper import DailyPickMapper

            picks = run_daily_pick()
            if picks:
                lines = "\n".join(
                    f"  {i+1}. {p['name']}（{p['code']}）—— {p['reason']}"
                    for i, p in enumerate(picks)
                )
                logger.info(f"🎯 今日荐股（{datetime.now().strftime('%Y-%m-%d')}）：\n{lines}")

                # 入库
                try:
                    mapper = DailyPickMapper()
                    with get_db_session() as session:
                        mapper.save_picks(session, date.today(), [
                            {
                                "stock_code": p["code"],
                                "stock_name": p["name"],
                                "reason": p["reason"],
                                "sources": "",
                            }
                            for p in picks
                        ])
                    logger.info("✅ 荐股结果已写入数据库")
                except Exception as db_err:
                    logger.error(f"❌ 荐股入库失败（表是否已建？）: {db_err}")
            else:
                logger.info("🎯 今日荐股：暂无推荐")
            return picks
        except Exception as e:
            logger.error(f"❌ [DailyPickScheduler] 荐股任务失败: {e}", exc_info=True)
            return []

    # ── 调度控制 ────────────────────────────────────────────────

    def start(self):
        """阻塞式启动，注册 08:00 定时任务后进入调度循环"""
        self.is_running = True
        schedule.every().day.at("08:00").do(self.run_once)
        logger.info("📅 [DailyPickScheduler] 已注册，每日 08:00 执行荐股")

        while self.is_running:
            schedule.run_pending()
            time.sleep(30)

    def start_in_thread(self) -> threading.Thread:
        """非阻塞启动，在独立线程中运行，返回线程对象"""
        t = threading.Thread(target=self.start, name="DailyPickScheduler", daemon=True)
        t.start()
        logger.info("📅 [DailyPickScheduler] 已在后台线程启动")
        return t

    def stop(self):
        self.is_running = False
        logger.info("🛑 [DailyPickScheduler] 已停止")


# ── 直接运行入口 ────────────────────────────────────────────────

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    )
    scheduler = DailyPickScheduler()
    try:
        scheduler.start()
    except KeyboardInterrupt:
        scheduler.stop()
