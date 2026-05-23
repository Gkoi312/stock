# /Users/zhangtengda/quanlai/src/agents/nodes/stoc_datatest.py
import sys
import os
import logging
from typing import Dict, Any

# 将项目根目录添加到Python路径中，以便导入其他模块
# 这假设 stoc_datatest.py 位于 src/agents/nodes/ 目录下
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.agents.nodes.get_stock_data import stock_data_node
from src.database import MySQLDatabase

# 配置日志记录器
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def run_test():
    """
    执行 get_stock_data.py 的测试
    """
    # 1. 创建一个虚拟的输入 "state"
    # 这模拟了工作流中前一个节点传递过来的信息
    mock_state: Dict[str, Any] = {
        "hot_topics": ["人工智能","化工","高端制造"],
        "bad_topics": ["房地产行业"],
        # 您可以根据需要添加或修改其他状态字段
    }
    
    logging.info(f"🚀 开始测试 stock_data_node，使用虚拟主题: {mock_state['hot_topics']}")

    # 2. 调用被测试的函数
    # 该函数将连接真实的数据库和LLM
    try:
        result_state = stock_data_node(mock_state)
        
        # 3. 打印和验证结果
        stock_data = result_state.get("stock_data", [])
        
        logging.info("✅ stock_data_node 执行完成。")
        
        if not stock_data:
            logging.warning("⚠️ 函数返回了空的股票数据。这可能是正常的，原因如下：")
            logging.warning("   - LLM未能根据主题找到相关的股票。")
            logging.warning("   - 找到的股票在 analysis_results 表中没有对应的最新分析记录。")
        else:
            logging.info(f"📊 成功获取到 {len(stock_data)} 条股票分析数据:")
            # 为了简洁，只打印第一条记录的摘要
            first_record = stock_data[0]
            logging.info(f"   - 示例记录 (股票代码: {first_record.get('stock_code')}, 名称: {first_record.get('stock_name')})")
            logging.info(f"   - 完整示例: {first_record}")

    except Exception as e:
        logging.error(f"❌ 测试执行过程中发生错误: {e}", exc_info=True)
        logging.error("   请确保：")
        logging.error("   - 数据库服务正在运行并且连接信息正确。")
        logging.error("   - GOOGLE_API_KEY 等环境变量已正确设置。")
        logging.error("   - `stock_sector_mapping` 和 `analysis_results` 表中有数据。")


if __name__ == "__main__":
    # 注意：运行此测试前，请确保您的数据库服务已启动，
    # 并且相关的环境变量（如 GOOGLE_API_KEY）已经设置。
    run_test()
