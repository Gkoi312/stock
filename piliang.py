# piliang.py
import logging
from typing import List, Dict
from src.database import MySQLDatabase
from src.data_fetcher import get_stock_sector_2 
from config.mysql_config import MYSQL_CONFIG
import time
import random
import os
import requests
# 配置日志
os.environ['http_proxy'] = ""
os.environ['https_proxy'] = ""
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def update_stock_sectors(db: MySQLDatabase, stock_codes: List[str]):
    """
    批量获取股票的板块信息并存入数据库。
    :param db: MySQLDatabase 实例
    :param stock_codes: 股票代码列表
    """
    if not stock_codes:
        logger.warning("股票代码列表为空，任务终止。")
        return

    all_sector_mappings = []

    cookie = "fullscreengg=1; fullscreengg2=1; qgqp_b_id=8edc6a916d970fe79a1ad7d7720ae75c; st_si=94393826558090; st_asi=delete; st_nvi=YsOEQzZWT8ifzmq5IoEzV3373; nid18=0b74fa364b37f57f937d43d086bbb144; nid18_create_time=1770189022732; gviem=8_eDVd4E-WjzvYQzXQ5y0ed57; gviem_create_time=1770189022732; st_pvi=71573518077015; st_sp=2026-02-04%2015%3A10%3A22; st_inirUrl=https%3A%2F%2Fquote.eastmoney.com%2Fcenter%2Fboardlist.html; st_sn=31; st_psi=20260204175355900-113200301353-8845079240"
    session = requests.Session()
    session.headers.update({
        'User-Agent': f'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/144.0.0.0 Safari/537.36'
    })
    for stock_code,stock_name in stock_codes:
        logger.info(f"正在处理股票: {stock_code}")
        sectors = get_stock_sector_2(stock_code,session)
        sleep_time = random.uniform(1, 3)
        time.sleep(sleep_time)  # 避免请求过于频繁
        if sectors:
            all_sector_mappings.append({
                "stock_code": stock_code,
                "stock_name": sectors['stock_name'],
                "sector_code": sectors['sector_code'],
                "sector_name": sectors['sector_name'],
                "is_core_member": False
            })
        else:
            logger.warning(f"未能获取到股票 {stock_code} 的板块信息。")

    if not all_sector_mappings:
        logger.info("没有需要更新的板块信息。")
        return

    # 准备批量插入/更新
    try:
        db.insert_stock_sector_mappings_batch(all_sector_mappings)
    except Exception as e:
        logger.error(f"批量更新股票板块信息失败: {e}")

def main():
    """主函数"""
    db = None
    try:
        # 初始化数据库连接
        db = MySQLDatabase(MYSQL_CONFIG)
        
        # 从数据库获取监控中的股票列表
        monitored_stocks = db.get_monitored_stocks_name()
        if not monitored_stocks:
            logger.warning("数据库中没有找到任何监控中的股票。")
            # 如果列表为空，可以提供一个默认列表用于测试
            # monitored_stocks = ['600519', '000001', '000858'] 
            # logger.info("使用默认股票列表进行测试: %s", monitored_stocks)

        # 执行批量更新任务
        update_stock_sectors(db, monitored_stocks)
        
    except Exception as e:
        logger.exception(f"执行批量任务时发生错误: {e}")
    finally:
        # 在这里不关闭连接池，由MySQLDatabase类管理
        logger.info("任务执行完毕。")


if __name__ == '__main__':
    main()
