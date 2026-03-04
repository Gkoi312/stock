# /Users/zhangtengda/quanlai/src/agents/run_stock_agent.py
import sys
import os
from typing import Any, Dict

# 确保项目根目录在导入路径中
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.agents.graph import create_agent_by_stock_code_graph

def main():
    """
    个股智能分析入口
    """
    # 1. 编译图
    app = create_agent_by_stock_code_graph()

    # 2. 从命令行接收股票代码，默认为 000063
    stock_code = sys.argv[1] if len(sys.argv) > 1 else "600089"

    # 3. 初始化符合 Agent_Stock_State 的状态
    inputs = {
        "stock_code": stock_code,
        "target_code": "",
        "stock_data": [],
        "history_records": [],
        "news": ""
    }

    print(f"\n[AI个股分析系统] 目标代码: {stock_code}")
    print("-" * 40)

    # 4. 运行并获取最终状态
    try:
        # 直接 invoke 获取最终状态
        final_state = app.invoke(inputs)

        # 5. 格式化输出关键结果
        print("\n[分析完成]")
        print(f"行业/板块: {final_state.get('target_code', '未知')}")
        
        if final_state.get('news'):
            print(f"\n[新闻概览]:\n{final_state['news'][:300]}...")
        
        print(f"历史: {final_state.get('history_records', '未知')}")
        print(f"指标: {final_state.get('stock_data', '未知')}")
        # 这里您可以根据 analyst_node 的具体输出逻辑打印分析结论
        final_state.get('analysis_result')
        
    except Exception as e:
        print(f"\n[运行时发生错误]: {e}")

def run_agent_logic(stock_code: str) -> Dict[str, Any]:
    """核心分析逻辑，供 CLI 和 API 共用"""
    app = create_agent_by_stock_code_graph()
    inputs = {
        "stock_code": stock_code,
        "target_code": "",
        "stock_data": [],
        "history_records": [],
        "news": "",
        "final_report": "" # 确保包含报告输出字段
    }
    # 运行图并获取最终状态
    return app.invoke(inputs)

if __name__ == "__main__":
    main()
