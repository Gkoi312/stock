import sys
import os

# 确保能导入 agents 包
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from agents.graph import create_agent_graph

if __name__ == "__main__":
    # 创建智能体应用
    app = create_agent_graph()
    
    print("--- 🚀 全来智能投资 Agent 启动 ---")
    
    # 运行工作流
    initial_input = {"task": "分析今日盘面"}
    result = app.invoke(initial_input)
    
    print("\n" + "="*40)
    print("📊 [最终分析报告]")
    print("="*40)
    print(result["final_report"])