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
    technical_view = state.get("technical_view",[])
    news = state.get("news",[])
    history_records = state.get("history_records",[])
    prompt = f"""
    角色：你是顶级多头分析师,请结合市场热点和情绪，股票交易数据和技术指分析个股。
    【热点新闻】: {news}
    【所属行业】: {target_code}
    【量化指标】: {stock_data}
    【技术分析】：{technical_view}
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
    technical_view = state.get("technical_view",[])
    prompt = f"""
    角色：你是顶级风险风控专家（空头），请结合市场热点和情绪，股票交易数据和技术指分析个股。
    你的目标是提出合理的论证，强调风险、挑战和负面指标。利用提供的研究和数据来突出潜在的不利因素并有效反驳看涨论点。

请用中文回答，重点关注以下几个方面：

- 风险和挑战：突出市场饱和、财务不稳定或宏观经济威胁等可能阻碍股票表现的因素
- 竞争劣势：强调市场地位较弱、创新下降或来自竞争对手威胁等脆弱性
- 负面指标：使用财务数据、市场趋势或最近不利消息的证据来支持你的立场
- 反驳看涨观点：用具体数据和合理推理批判性分析看涨论点，揭露弱点或过度乐观的假设
- 参与讨论：以对话风格呈现你的论点，直接回应看涨分析师的观点并进行有效辩论，而不仅仅是列举事实

    【热点新闻】: {news}
    【所属行业】: {target_code}
    【量化指标】: {stock_data}
    
    【技术分析】：{technical_view}
    多头观点：{bull_view}


    """
    response = _llm.invoke(prompt)
    print(response.content)
    return {"bear_view": response.content}


def judge_analyst_node(state: AgentState):
    """首席执行官：汇总、平衡、定论"""
    _llm = state.get("llm") or default_llm
    news = state.get("news", [])
    bull_view = state.get("bull_view", "")
    ##bear_view = state.get("bear_view","")
    target_code = state.get("target_code", [])
    stock_data = state.get("stock_data", [])
    history_records = state.get("history_records",[])
    technical_view = state.get("technical_view",[])
    prompt = f"""
    作为投资组合经理和辩论主持人，您的职责是批判性地评估这轮辩论并做出明确决策：支持看跌分析师、看涨分析师，或者仅在基于所提出论点有强有力理由时选择持有。
简洁地总结双方的关键观点，重点关注最有说服力的证据或推理。您的建议——买入、卖出或持有——必须明确且可操作。避免仅仅因为双方都有有效观点就默认选择持有；要基于辩论中最强有力的论点做出承诺。

此外，为交易员制定详细的投资计划。这应该包括：

您的建议：基于最有说服力论点的明确立场。
理由：解释为什么这些论点导致您的结论。
战略行动：实施建议的具体步骤。
📊 目标价格分析：基于所有可用报告（基本面、新闻、情绪），提供全面的目标价格区间和具体价格目标。考虑：
- 基本面报告中的基本估值
- 新闻对价格预期的影响
- 情绪驱动的价格调整
- 技术支撑/阻力位
- 根据技术面形势判断短期价格走势（上涨/下跌）
- 根据行业和趋势判断长期价格走势（上涨/下跌）
💰 您必须提供具体的目标价格 - 不要回复"无法确定"或"需要更多信息"。
    多头意见：{state.get("bull_view", "")}
    空头意见：{state.get("bear_view", "")}
    
    【热点新闻】: {news}
    【所属行业】: {target_code}
    【量化指标】: {stock_data}
    【历史数据】: {history_records}
    【技术分析】：{technical_view}


    """
    response = _llm.invoke(prompt)
    print(response.content)
    return {"judge_report": response.content}