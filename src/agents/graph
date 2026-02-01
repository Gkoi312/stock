from langgraph.graph import StateGraph, END
from .schemas import AgentState

# 导入所有节点
from .nodes.news_collector import news_collector_node
from .nodes.ticker_mapper import ticker_mapper_node
from .nodes.stock_data import stock_data_node
from .nodes.analyst import analyst_node

def create_agent_graph():
    """
    构建并编译 LangGraph 工作流
    """
    workflow = StateGraph(AgentState)

    # 1. 添加节点
    workflow.add_node("news_collector", news_collector_node)
    workflow.add_node("ticker_mapper", ticker_mapper_node)
    workflow.add_node("stock_data", stock_data_node)
    workflow.add_node("analyst", analyst_node)

    # 2. 定义边 (流程控制)
    workflow.set_entry_point("news_collector")
    workflow.add_edge("news_collector", "ticker_mapper")
    workflow.add_edge("ticker_mapper", "stock_data")
    workflow.add_edge("stock_data", "analyst")
    workflow.add_edge("analyst", END)

    # 3. 编译
    return workflow.compile()