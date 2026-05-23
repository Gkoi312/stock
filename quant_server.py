# main.py
import logging
import sys
import threading

from flask import Flask, request, jsonify

from config.mysql_config import MYSQL_CONFIG
from config.email_config import EMAIL_CONFIG
from config.scheduler_config import SCHEDULER_CONFIG
from config.redis_config import REDIS_CONFIG
from src.cache.redis_client import init_redis
from src.scheduler import QuantScheduler
from src.agents.daily_pick.scheduler import DailyPickScheduler

QUANT_API_PORT = 5001
scheduler = None
api_app = Flask(__name__)


@api_app.route('/api/analyze-stock', methods=['POST'])
def analyze_stock():
    data = request.get_json()
    if not data or not data.get('stock_code'):
        return jsonify({'msg': 'stock_code is required'}), 400
    if not scheduler:
        return jsonify({'msg': '调度器未初始化'}), 503
    threading.Thread(
        target=scheduler.run_single_stock,
        args=(data['stock_code'].strip(),),
        daemon=True,
    ).start()
    return jsonify({'msg': f"{data['stock_code']} 量化分析已触发"}), 200


def main():
    global scheduler
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('quant_mysql.log', encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
    )

    config = {
        'mysql_config': MYSQL_CONFIG,
        'email_config': EMAIL_CONFIG,
        'scheduler_config': SCHEDULER_CONFIG
    }

    init_redis(REDIS_CONFIG)
    scheduler = QuantScheduler(config)

    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        logging.info("Running in single-shot 'test' mode.")
        try:
            scheduler.run_analysis_task()
            logging.info("Test run completed successfully.")
        except Exception as e:
            logging.error(f"Test run failed: {e}", exc_info=True)
    else:
        api_thread = threading.Thread(
            target=lambda: api_app.run(host='127.0.0.1', port=QUANT_API_PORT, use_reloader=False),
            daemon=True,
        )
        api_thread.start()
        logging.info(f"Quant API 已启动，端口 {QUANT_API_PORT}")

        DailyPickScheduler().start_in_thread()

        logging.info("Starting in continuous scheduling mode.")
        try:
            scheduler.start()
        except KeyboardInterrupt:
            scheduler.stop()
            logging.info("程序已手动停止。")
        except Exception as e:
            logging.error(f"程序运行出错: {e}", exc_info=True)
            scheduler.stop()


if __name__ == '__main__':
    main()
