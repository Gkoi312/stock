import logging
from agents.graph import create_agent_graph

# 配置日志，确保能看到节点内的 logging.info
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def run_stock_agent(task_description: str):
    # 1. 编译图
    app = create_agent_graph()

    # 2. 准备初始状态 (必须符合 AgentState 的定义)
    initial_state = {
        "task": task_description,
        "hot_topics": [],
        "bad_topics": [],
        "target_codes": [],
        "stock_data": [],
        "final_report": ""
    }

    # --------------------------------------------------
    # 方式 A: 流式输出 (推荐！可以看清每个节点的返回结果)
    # --------------------------------------------------
    print("🚀 Agent 开始工作...\n")
    
    # event 的格式是: { "节点名称": { "更新的状态字段": 值 } }
    for event in app.stream(initial_state):
        for node_name, output in event.items():
            print(f"--- 节点 [{node_name}] 运行完毕 ---")
            # 这里就是你取每个节点返回结果的地方
            print(f"该节点更新的内容: {output}\n")

    # --------------------------------------------------
    # 方式 B: 直接获取最终结果
    # --------------------------------------------------
    final_state = app.invoke(initial_state)
    # print("最终分析报告：")
    # print(final_state["final_report"])

if __name__ == "__main__":
    user_query = "分析一下最近新闻内容，并推荐相关个股"
    run_stock_agent(user_query)