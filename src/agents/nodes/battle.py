from ..schemas import Agent_Stock_State
from ..agent_config import llm as default_llm
import logging
import json
import re

logger = logging.getLogger(__name__)


def _overlap_ratio(a: str, b: str) -> float:
    """计算两段文本的语义重叠率，用于检测观点是否收敛。
    中文按字符 2-gram 切分，英文/数字/指标按 token 切分，
    两者混合使用以覆盖中英混杂的金融分析文本。"""
    if not a or not b:
        return 0.0

    def tokenize(text: str) -> set:
        tokens = set()
        # 1. 英文/数字/指标 token（如 "RSI=42"、"MACD"、"MA20"、"DIF=-30.75"）
        for m in re.finditer(r'[A-Za-z0-9.\-+/%=]+', text):
            token = m.group().strip('.-+/%=')
            if len(token) >= 2:
                tokens.add(token.lower())
        # 2. 中文按字符 bigram 切分（无空格分词，2-gram 是中文语义的最小载体）
        chinese_only = re.sub(r'[^一-鿿]', '', text)
        for i in range(len(chinese_only) - 1):
            tokens.add(chinese_only[i:i+2])
        return tokens

    tokens_a = tokenize(a)
    tokens_b = tokenize(b)
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / min(len(tokens_a), len(tokens_b))


def _is_debate_converged(history: list) -> bool:
    """检测最近两轮观点是否高度重复（收敛）"""
    if len(history) < 2:
        return False
    last, prev = history[-1], history[-2]
    bull_overlap = _overlap_ratio(last.get("bull", ""), prev.get("bull", ""))
    bear_overlap = _overlap_ratio(last.get("bear", ""), prev.get("bear", ""))
    return bull_overlap > 0.6 and bear_overlap > 0.6


def bull_analyst_node(state: Agent_Stock_State):
    """看涨分析师：第1轮发表初论，后续轮次针对空头上轮论点进行反驳"""
    _llm = state.get("llm") or default_llm
    target_code = state.get("target_code", [])
    stock_data = state.get("stock_data", [])
    technical_view = state.get("technical_view", [])
    news = state.get("news", [])
    debate_round = state.get("debate_round", 1)
    debate_history = state.get("debate_history", [])

    # 构建历史上下文：让多头看到上一轮空头的论点
    history_context = ""
    if debate_round > 1 and debate_history:
        last = debate_history[-1]
        history_context = f"""
【上一轮辩论回顾（第{last['round']}轮）】
- 你（多头）上轮论点：{last.get('bull', '')}
- 空头上轮反驳：{last.get('bear', '')}
- 本轮辩题焦点：{last.get('key_dispute', '请针对分歧点深化论证')}

请在本轮中，重点针对空头的反驳进行有力回应，并强化你的核心论点。
"""

    prompt = f"""
角色：你是顶级多头分析师（第{debate_round}轮辩论），请结合市场热点和情绪、股票交易数据和技术指标分析个股。
{history_context}
【热点新闻】: {news}
【所属行业】: {target_code}
【量化指标】: {stock_data}
【技术分析】：{technical_view}

任务：请利用【链式思考 (CoT)】分析为什么当前局势对该股有利？
步骤要求：
1. 识别利好因子或者技术指标。
2. 推导这些因子或者指标如何转化为股价上涨动力。
{"3. 针对空头上轮反驳，逐点回应并指出其论点的薄弱之处。" if debate_round > 1 else ""}
"""
    response = _llm.invoke(prompt)
    logger.info(f"[第{debate_round}轮] 多头观点生成完毕")
    return {"bull_view": response.content}


def bear_analyst_node(state: Agent_Stock_State):
    """空头分析师：每轮读取当轮多头论点进行针对性反驳"""
    _llm = state.get("llm") or default_llm
    news = state.get("news", [])
    bull_view = state.get("bull_view", "")
    target_code = state.get("target_code", [])
    stock_data = state.get("stock_data", [])
    technical_view = state.get("technical_view", [])
    debate_round = state.get("debate_round", 1)
    debate_history = state.get("debate_history", [])

    history_context = ""
    if debate_round > 1 and debate_history:
        last = debate_history[-1]
        history_context = f"""
【上一轮辩论回顾（第{last['round']}轮）】
- 多头上轮论点：{last.get('bull', '')}
- 你（空头）上轮反驳：{last.get('bear', '')}
- 本轮辩题焦点：{last.get('key_dispute', '请针对分歧点深化论证')}

请在本轮中，针对多头新的回应进行更深层次的反驳，避免重复上轮论点。
"""

    prompt = f"""
角色：你是顶级风险分析师（看空立场，第{debate_round}轮辩论），请结合市场热点和情绪、股票交易数据和技术指标分析个股。
⚠️ 你的职责是从风险角度审视问题，找出潜在隐患和负面信号——这不等于建议做空（A股散户无法做空），而是帮助投资者识别风险、规避陷阱。
{history_context}
你的目标是提出合理的论证，强调风险、挑战和负面指标，并有效反驳多头本轮最新论点。

请用中文回答，重点关注以下几个方面：
- 风险和挑战：突出市场饱和、财务不稳定或宏观经济威胁等可能阻碍股票表现的因素
- 竞争劣势：强调市场地位较弱、创新下降或来自竞争对手威胁等脆弱性
- 负面指标：使用财务数据、市场趋势或最近不利消息的证据来支持你的立场
- 反驳看涨观点：用具体数据和合理推理批判性分析多头本轮论点，揭露弱点或过度乐观的假设

【热点新闻】: {news}
【所属行业】: {target_code}
【量化指标】: {stock_data}
【技术分析】：{technical_view}
【多头本轮论点】：{bull_view}
"""
    response = _llm.invoke(prompt)
    logger.info(f"[第{debate_round}轮] 空头观点生成完毕")
    return {"bear_view": response.content}


def judge_analyst_node(state: Agent_Stock_State):
    """裁判：每轮评估辩论质量，决定是否继续或终裁，并更新辩论历史"""
    _llm = state.get("llm") or default_llm
    news = state.get("news", [])
    bull_view = state.get("bull_view", "")
    bear_view = state.get("bear_view", "")
    target_code = state.get("target_code", [])
    stock_data = state.get("stock_data", [])
    history_records = state.get("history_records", [])
    technical_view = state.get("technical_view", [])
    debate_round = state.get("debate_round", 1)
    max_rounds = state.get("max_rounds", 3)
    debate_history = state.get("debate_history", [])

    # 构建历史摘要供裁判参考
    history_summary = ""
    if debate_history:
        history_summary = "【历轮辩论摘要】\n"
        for record in debate_history:
            history_summary += f"第{record['round']}轮 - 多头：{record['bull'][:100]}... 空头：{record['bear'][:100]}...\n"

    remaining_rounds = max_rounds - debate_round
    prompt = f"""
作为投资组合经理和辩论裁判，请评估本轮（第{debate_round}轮）多空辩论，并决定是否需要继续辩论。

⚠️ A股市场约束：散户无法做空，终裁结论请面向实际可操作场景：
  - 买入（buy）：建议建仓/加仓
  - 卖出-回避（sell）：建议持仓者离场，观望者不要入场——这不是做空指令
  - 观望（hold）：维持现有判断，等信号更明确

{history_summary}
【本轮多头论点】：{bull_view}
【本轮空头论点】：{bear_view}

【市场数据参考】
- 热点新闻：{news}
- 所属行业：{target_code}
- 量化指标：{stock_data}
- 历史数据：{history_records}
- 技术分析：{technical_view}

评估要求：
1. 判断双方本轮论点是否有新的实质性内容（避免复读）
2. 评估当前你的结论置信度（0~1）
3. 如果置信度 >= 0.8 或剩余轮次为 0，给出终裁；否则可要求继续辩论并指明下轮焦点

注意：当前还剩 {remaining_rounds} 轮可用。如果双方论据质量相当、信号确实模糊，应诚实给出「观望」结论——不要强行选边。只有在你明确判断多（空）方观点质量明显占优时，才给出方向性结论。

必须严格返回如下 JSON，不包含任何 Markdown 或额外说明：
{{
  "verdict": "买入 或 卖出-回避 或 观望 或 继续辩论",
  "confidence": 0.0到1.0之间的小数,
  "key_dispute": "下轮辩题焦点（仅 verdict=continue 时填写，否则填空字符串）",
  "summary": "本轮辩论总结，不超过200字",
  "target_price": "目标价格区间，如 12.5~14.0",
  "reason": "终裁理由（仅 verdict!=continue 时填写，否则填空字符串）"
}}
"""
    response = _llm.invoke(prompt)
    raw = response.content.strip()

    # 解析 judge 返回的 JSON
    try:
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        judge_data = json.loads(raw)
    except Exception as e:
        logger.warning(f"[第{debate_round}轮] judge JSON 解析失败，降级处理: {e}")
        judge_data = {
            "verdict": "观望",
            "confidence": 0.5,
            "key_dispute": "",
            "summary": raw[:200],
            "target_price": "",
            "reason": raw[:200],
        }

    verdict = judge_data.get("verdict", "观望")
    confidence = float(judge_data.get("confidence", 0.5))

    # 将本轮记录写入历史
    new_history = debate_history + [{
        "round": debate_round,
        "bull": bull_view,
        "bear": bear_view,
        "key_dispute": judge_data.get("key_dispute", ""),
        "summary": judge_data.get("summary", ""),
    }]

    # 判断是否继续
    should_continue = (
        verdict == "继续辩论"
        and debate_round < max_rounds
        and not _is_debate_converged(new_history)
        and 0.3 <= confidence < 0.8
    )

    logger.info(f"[第{debate_round}轮] 裁判结论: verdict={verdict}, confidence={confidence:.2f}, continue={should_continue}")

    return {
        "judge_report": raw,
        "debate_history": new_history,
        "debate_round": debate_round + 1,
        "debate_continue": should_continue,
        "debate_confidence": confidence,
    }
