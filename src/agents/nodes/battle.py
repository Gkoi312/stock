from ..schemas import AgentState
from ..schemas import Agent_Stock_State
from ..agent_config import llm as default_llm
import logging
import json
logger = logging.getLogger(__name__)

def bull_analyst_node(state: Agent_Stock_State):
    """看涨分析师：寻找机会，使用 CoT 逻辑"""
    _llm = state.get("llm") or default_llm
    target_code = state.get("target_code", [])
    stock_data = state.get("stock_data", [])
    news = state.get("news",[])
    history_records = state.get("history_records",[])
    prompt = f"""
    角色：你是顶级多头分析师,请结合市场热点和情绪，股票交易数据和技术指分析个股。
    【热点新闻】: {news}
    【所属行业】: {target_code}
    【量化指标】: {stock_data}
    【历史数据】: {history_records}
    任务：请利用【链式思考 (CoT)】分析为什么当前局势对该股有利？
    步骤要求：
    1. 识别利好因子或者技术指标。
    2. 推导这些因子或者指标如何转化为股价上涨动力。
    """
    response = _llm.invoke(prompt)
    print(response.content)
    return {"bull_view": response.content}

def bear_analyst_node(state: AgentState):
    """空头分析师：寻找风险，反驳多头"""
    _llm = state.get("llm") or default_llm
    news = state.get("news", [])
    bull_view = state.get("bull_view", "")
    ##bear_view = state.get("bear_view","")
    target_code = state.get("target_code", [])
    stock_data = state.get("stock_data", [])
    history_records = state.get("history_records",[])
    prompt = f"""
    角色：你是顶级风险风控专家（空头），请结合市场热点和情绪，股票交易数据和技术指分析个股。

    【热点新闻】: {news}
    【所属行业】: {target_code}
    【量化指标】: {stock_data}
    【历史数据】: {history_records}
    多头观点：{bull_view}

    任务：利用【链式思考 (CoT)】进行反驳。
    步骤要求：
    1. 找出多头逻辑中的盲点和乐观偏差。
    2. 识别当前局势下最致命的 3 个风险。
    3. 推导最坏的情况下，市场会如何下跌。
    """
    response = _llm.invoke(prompt)
    print(response.content)
    return {"bear_view": response.content}


def judge_analyst_node(state: AgentState):
    """首席执行官：汇总、平衡、定论"""
    _llm = state.get("llm") or default_llm
    prompt = f"""
    作为投资组合经理和辩论主持人，您的职责是批判性地评估这轮辩论并做出明确决策：支持看跌分析师、看涨分析师，或者仅在基于所提出论点有强有力理由时选择持有。
    总结双方的关键观点
    多头意见：{state.get("bull_view", "")}
    空头意见：{state.get("bear_view", "")}


    """
    response = _llm.invoke(prompt)
    print(response.content)
    return {"judge_report": response.content}