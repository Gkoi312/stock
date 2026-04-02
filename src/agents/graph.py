from langgraph.graph import StateGraph, END
from .schemas import AgentState
from .schemas import Agent_Stock_State
# 导入所有节点
from .nodes.news_collector import news_collector_node
from .nodes.get_stock_data import stock_data_node
from .nodes.analyst import analyst_node
from .nodes.technical import technical_analyst_node
from .nodes.news_collector import news_collector_node_stock
from .nodes.get_stock_data import get_stock_detail_data
from .nodes.battle import bear_analyst_node
from .nodes.battle import bull_analyst_node
from .nodes.battle import judge_analyst_node
def create_agent_graph():
    """
    构建并编译 LangGraph 工作流
    """
    workflow = StateGraph(AgentState)

    # 1. 添加节点
    workflow.add_node("news_collector", news_collector_node)
    workflow.add_node("stock_data", stock_data_node)
    workflow.add_node("analyst", analyst_node)

    # 2. 定义边 (流程控制)
    workflow.set_entry_point("news_collector")
    workflow.add_edge("news_collector", "stock_data")
    workflow.add_edge("stock_data", "analyst")
    workflow.add_edge("analyst", END)

    # 3. 编译
    return workflow.compile()

def create_agent_by_stock_code_graph():
    """"
    LangGraph 工作流-个股
    """
    workflow =StateGraph(Agent_Stock_State)

    workflow.add_node("news_collector",news_collector_node_stock)
    workflow.add_node("stock_data",get_stock_detail_data)
    workflow.add_node("analyst",analyst_node)
    workflow.add_node("bear_analyst_node",bear_analyst_node)
    workflow.add_node("bull_analyst_node",bull_analyst_node)
    workflow.add_node("judge_analyst_node",judge_analyst_node)
    workflow.add_node("technical_analyst_node",technical_analyst_node)

    workflow.set_entry_point("stock_data")
    workflow.add_edge("stock_data","news_collector")
    workflow.add_edge("news_collector","technical_analyst_node")
    workflow.add_edge("technical_analyst_node","bull_analyst_node") 
    workflow.add_edge("bull_analyst_node","bear_analyst_node")
    workflow.add_edge("bear_analyst_node","judge_analyst_node")
    workflow.add_edge("judge_analyst_node","analyst")
    workflow.add_edge("analyst",END)                                                               
    return workflow.compile()