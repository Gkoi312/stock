from langgraph.graph import StateGraph, END
from .schemas import AgentState
from .schemas import Agent_Stock_State
# 导入所有节点
from .nodes.news_collector import news_collector_node
from .nodes.get_stock_data import stock_data_node
from .nodes.analyst import analyst_node, market_analyst_node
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
    workflow.add_node("analyst", market_analyst_node)

    # 2. 定义边 (流程控制)
    workflow.set_entry_point("news_collector")
    workflow.add_edge("news_collector", "stock_data")
    workflow.add_edge("stock_data", "analyst")
    workflow.add_edge("analyst", END)

    # 3. 编译
    return workflow.compile()

def _should_continue_debate(state: Agent_Stock_State) -> str:
    """多轮辩论终止条件路由，任意一层触发即终止"""
    debate_round = state.get("debate_round", 1)
    max_rounds = state.get("max_rounds", 3)
    confidence = state.get("debate_confidence", 0.0)
    debate_continue = state.get("debate_continue", False)

    # 层1：硬上限（debate_round 在 judge 节点执行后已 +1）
    if debate_round > max_rounds:
        return "end"
    # 层2：置信度过高（结论已明确）或过低（数据不足，继续无意义）
    if confidence >= 0.8 or confidence < 0.3:
        return "end"
    # 层3：judge 主动终裁 或 观点收敛（已在 judge 节点内判断并写入 debate_continue）
    if not debate_continue:
        return "end"
    return "continue"


def create_agent_by_stock_code_graph():
    """"
    LangGraph 工作流-个股（含多轮辩论循环）
    """
    workflow = StateGraph(Agent_Stock_State)

    workflow.add_node("news_collector", news_collector_node_stock)
    workflow.add_node("stock_data", get_stock_detail_data)
    workflow.add_node("analyst", analyst_node)
    workflow.add_node("bear_analyst_node", bear_analyst_node)
    workflow.add_node("bull_analyst_node", bull_analyst_node)
    workflow.add_node("judge_analyst_node", judge_analyst_node)
    workflow.add_node("technical_analyst_node", technical_analyst_node)

    workflow.set_entry_point("stock_data")
    workflow.add_edge("stock_data", "news_collector")
    workflow.add_edge("news_collector", "technical_analyst_node")
    workflow.add_edge("technical_analyst_node", "bull_analyst_node")
    workflow.add_edge("bull_analyst_node", "bear_analyst_node")
    workflow.add_edge("bear_analyst_node", "judge_analyst_node")
    # 条件边：继续辩论 → 回到 bull，终止 → 进入最终报告
    workflow.add_conditional_edges(
        "judge_analyst_node",
        _should_continue_debate,
        {"continue": "bull_analyst_node", "end": "analyst"},
    )
    workflow.add_edge("analyst", END)
    return workflow.compile()