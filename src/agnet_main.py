import sys
import os
import logging

# 确保能导入 agents 包
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from agents.graph import create_agent_graph

if __name__ == "__main__":

    logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
            logging.FileHandler('quant_angent.log', encoding='utf-8'),
            logging.StreamHandler(sys.stdout)
        ]
)
    # 创建智能体应用
    app = create_agent_graph()

    logging.info("--- 🚀 全来智能投资 Agent 启动 ---")

    # 运行工作流
    initial_input = {"task": "分析今日盘面"}
    result = app.invoke(initial_input)

    logging.info("--- 📊 [最终分析报告] ---")
    logging.info(result["final_report"])