from ..schemas import AgentState
from ..agent_config import llm
import logging

logging.basicConfig(level=logging.INFO)

def analyst_node(state: AgentState):
    """
    [分析 Agent] 生成最终建议
    """
    logging.info("\n💡 [4/4] 正在生成投资分析报告...")
    
    topics = state["hot_topics"]
    risk = state["bad_topics"]
    data = state["stock_data"]
    
    if not data:
        return {"final_report": "⚠️ 由于数据获取失败，无法生成详细分析报告。"}

    prompt = f"""
    你是一名顶级基金经理。请根据以下信息撰写针对近期的投资参考建议。
    
    1. 市场可能存在的机会热点: {topics}
    2. 市场可能存在的风险预警: {risk}
    3. 相关个股数据: {data}
    
    要求:
    - 分析热点持续性。
    - 评估风险预警的严重性。
    - 结合量价数据（涨跌幅、换手率）点评个股优劣。
    - 给出明确操作建议（买入/观望/止盈）。
    """
    
    response = llm.invoke(prompt)
    return {"final_report": response.content}