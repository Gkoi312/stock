# main.py
import logging
import sys
import time

from config.mysql_config import MYSQL_CONFIG
from config.email_config import EMAIL_CONFIG
from config.scheduler_config import SCHEDULER_CONFIG
from src.scheduler import QuantScheduler


def main():
    """主函数"""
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

    scheduler = QuantScheduler(config)

    # Check for test mode argument
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        logging.info("Running in single-shot 'test' mode.")
        try:
            scheduler.run_analysis_task()
            logging.info("Test run completed successfully.")
        except Exception as e:
            logging.error(f"Test run failed: {e}", exc_info=True)
    else:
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
