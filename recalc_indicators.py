"""
临时脚本：从 baostock 拉取真实 EOD 数据，重新计算并回填所有股票近 10 个交易日的技术指标。
"""
import sys
import logging
import pandas as pd
import baostock as bs

from config.mysql_config import MYSQL_CONFIG
from src.database import MySQLDatabase
from src.data_fetcher import fetch_baostock_batch_item
from src.technical_analysis import TechnicalAnalyzer

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)


def recalc(days_history: int = 120, recalc_days: int = 10):
    db = MySQLDatabase(MYSQL_CONFIG)
    analyzer = TechnicalAnalyzer()

    stock_codes = db.get_monitored_stocks()
    logger.info(f"共 {len(stock_codes)} 只股票需要回填")

    lg = bs.login()
    if lg.error_code != '0':
        logger.error(f"baostock 登录失败: {lg.error_msg}")
        return

    success, failed = 0, []
    try:
        for i, code in enumerate(stock_codes, 1):
            try:
                raw = fetch_baostock_batch_item(code, days_history)
                if raw.empty or len(raw) < 20:
                    logger.warning(f"[{i}/{len(stock_codes)}] {code} 数据不足，跳过")
                    failed.append(code)
                    continue

                indicators = analyzer.calculate_all(raw)
                # 只取最近 recalc_days 行
                rows_to_update = indicators.tail(recalc_days)

                for calc_date, row in rows_to_update.iterrows():
                    indicators_dict = {
                        k: (float(v) if not pd.isna(v) else None)
                        for k, v in row.items()
                    }
                    db.save_technical_indicators(code, calc_date, indicators_dict)

                logger.info(f"[{i}/{len(stock_codes)}] {code} 回填 {len(rows_to_update)} 天完成")
                success += 1

            except Exception as e:
                logger.error(f"[{i}/{len(stock_codes)}] {code} 失败: {e}")
                failed.append(code)

    finally:
        bs.logout()
        logger.info("baostock 已登出")

    logger.info(f"完成：成功 {success} 只，失败 {len(failed)} 只")
    if failed:
        logger.warning(f"失败列表: {failed}")


if __name__ == '__main__':
    recalc()
