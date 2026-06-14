from ..schemas import AgentState
from ..schemas import Agent_Stock_State
from ..agent_config import llm as default_llm
import logging
import json
logger = logging.getLogger(__name__)

def market_analyst_node(state: AgentState):
    """
    [大盘分析 Agent] 生成结构化报告（无辩论环节，用于大盘/市场概览）
    """
    logging.info("\n💡 [4/4] 正在生成格式化投资分析报告...")

    topics = state.get("hot_topics", [])
    risks = state.get("bad_topics", [])
    stock_data = state.get("stock_data", [])
    news = state.get("news",[])
    stock_name = state.get("stock_name", "") or ""
    stock_code = state.get("stock_code", "")

    if not stock_data:
        display_name = stock_name if stock_name else f"股票{stock_code or '未知'}"
        fallback = json.dumps({
            "stock_details": [{
                "name": display_name,
                "code": stock_code or "未知",
                "price": "N/A",
                "recommendation": "观望",
                "tp": "N/A",
                "sl": "N/A",
                "reason": "量化数据缺失，无法进行有效技术分析，建议检查数据源或等待数据更新。"
            }],
            "market_analysis": "数据不足，无法生成市场分析。"
        }, ensure_ascii=False)
        return {"final_report": fallback}

    # 1. 构造强约束的 Prompt
    prompt = f"""
    你是一名顶级基金经理，面向 A 股散户投资者提供建议。请结合市场热点和情绪，股票交易数据和技术指标，生成一份结构化的投资报告。

⚠️ A股市场重要约束：散户无法做空（融券门槛高、标的少），因此你的建议必须符合实际可操作场景：
  - 「买入」：建议建仓/加仓，预期股价上涨盈利
  - 「观望」：不建议入场，等信号更明确
  - 「卖出/回避」：建议持仓者离场/减仓（不是做空！只是不看好后市，先出来避险）

    【热点新闻】: {news}
    【市场机会】: {topics}
    【风险预警】: {risks}
    【个股数据】: {stock_data}

    要求严格按以下 JSON 格式返回，不要包含任何其他说明文字或 Markdown 标签：
    {{
        "market_analysis": "这里是针对近期新闻热点的分析建议，控制在300字以内，逻辑清晰。",
        "stock_details": [
            {{
                "name": "{stock_name}",
                "code": "{stock_code}",
                "price": "当前价格",
                "recommendation": "买入/观望/卖出/卖出/回避（按上文场景说明选择）",
                "tp": "目标价格（买入=止盈位，卖出=理想卖出价，均应 > 现价）",
                "sl": "止损价格（买入=止损位，卖出=割肉底线，均应 < 现价）",
                "reason": "简短建议理由"
            }}
        ]
    }}
    """

    try:
        # 2. 调用模型并解析 JSON
        _llm = state.get("llm") or default_llm
        response = _llm.invoke(prompt)
        logging.info(f"f:llm返回信息: {response}")
        content = response.content.strip()

        # 清洗可能存在的 Markdown 格式
        if content.startswith("```json"): content = content[7:]
        if content.endswith("```"): content = content[:-3]

        report_data = json.loads(content)

        # 3. 返回 JSON 字符串（与 analyst_node 保持一致，供下游 clean_and_parse_llm_json 解析）
        return {
            "final_report": json.dumps(report_data, ensure_ascii=False)
        }

    except Exception as e:
        logger.error(f"❌ 报告生成或解析失败: {e}")
        return {"final_report": json.dumps({"error": f"报告生成或解析失败: {e}"}, ensure_ascii=False)}

def _build_fact_card(stock_data: list) -> str:
    """从 stock_data 提取精确技术指标值，格式化为 LLM 可直接引用的「事实卡片」。

    LLM 不允许修改这些数值——只能在其基础上添加解读（如"偏弱""超买""动能不足"）。
    这从架构上消除「LLM 复述数字出错」带来的 factual_consistency 方差。
    """
    if not stock_data:
        return "（无量化数据）"

    latest = stock_data[0]
    # 所有数值保留 2 位小数（与 fixture 精度对齐），LLM 不得修改
    lines = ["【以下数值为精确数据，禁止修改、四舍五入或概括——直接引用】", ""]

    def v(key, label="", default="N/A"):
        val = latest.get(key)
        if val is None or val == "N/A":
            return f"{label}: N/A"
        try:
            fval = float(val)
            # ATR / change_pct / bb_position 保留更多精度
            if key in ("atr", "change_pct", "bb_position"):
                return f"{label}: {fval:.2f}" if label else f"{fval:.2f}"
            elif key == "volume" or key == "vol_ma5":
                # 成交量：同时给「股」和「万股」
                return f"{label}: {fval:,.0f}股（{fval/10000:.2f}万股）" if label else f"{fval:,.0f}股"
            elif abs(fval) < 1:
                return f"{label}: {fval:.4f}" if label else f"{fval:.4f}"
            else:
                return f"{label}: {fval:.2f}" if label else f"{fval:.2f}"
        except (ValueError, TypeError):
            return f"{label}: {val}" if label else str(val)

    lines.append(f"价格: {v('price')}  涨跌幅: {v('change_pct')}%")
    lines.append(f"RSI(14): {v('rsi')}")
    lines.append(f"MACD DIF: {v('macd')}  MACD DEA: {v('macd_signal')}  MACD柱: {v('macd_hist')}")
    lines.append(f"ATR(14): {v('atr')}")
    lines.append(f"MA5: {v('ma5')}  MA10: {v('ma10')}  MA20: {v('ma20')}  MA60: {v('ma60')}")
    lines.append(f"布林上轨: {v('boll_upper')}  中轨: {v('boll_middle')}  下轨: {v('boll_lower')}  位置: {v('bb_position')}")
    lines.append(f"成交量: {v('volume')}  5日均量: {v('vol_ma5')}")
    lines.append(f"开盘: {v('open')}  最高: {v('high')}  最低: {v('low')}  收盘: {v('close')}")

    return "\n".join(lines)


def analyst_node(state: Agent_Stock_State):
    """
    [分析 Agent] 生成结构化报告
    """
    logging.info("\n💡 [4/4] 正在生成格式化投资分析报告...")

    target_code = state.get("target_code", [])
    stock_data = state.get("stock_data", [])
    news = state.get("news",[])
    history_records = state.get("history_records",[])
    judge_report = state.get("judge_report",[])
    debate_confidence = state.get("debate_confidence", 0.0)
    stock_name = state.get("stock_name", "") or ""
    stock_code = state.get("stock_code", "")

    # 构建精确数值卡片，LLM 只解读不编数
    fact_card = _build_fact_card(stock_data)
    if not stock_data:
        # 数据缺失时仍需返回合法 JSON，避免下游 clean_and_parse_llm_json 解析失败
        # 导致整个评测链路断裂（case_005 场景）
        display_name = stock_name if stock_name else f"股票{stock_code or '未知'}"
        fallback = json.dumps({
            "stock_details": [{
                "name": display_name,
                "code": stock_code or "未知",
                "price": "N/A",
                "recommendation": "观望",
                "tp": "N/A",
                "sl": "N/A",
                "reason": "量化数据缺失（recent_analysis 和 history_records 均为空），无法进行有效的技术分析，建议检查数据源或等待数据更新。"
            }]
        }, ensure_ascii=False)
        return {"final_report": fallback}

    # 1. 构造强约束的 Prompt
    prompt = f"""
    你是一名顶级基金经理，面向 A 股散户投资者提供建议。请综合多空双方观点和裁判的判断，生成一份结构化的投资报告。

⚠️ A股市场重要约束：散户无法做空（融券门槛高、标的少），因此你的建议必须符合实际可操作场景：
  - 「买入」：建议建仓/加仓，预期股价上涨盈利
  - 「观望」：不建议入场，等信号更明确
  - 「卖出/回避」：建议持仓者离场/减仓（不是做空！只是不看好后市，先出来避险）
    * 如果用户未持有此股，「卖出/回避」等同于「观望」，即不要买
    * 如果用户持有此股，「卖出/回避」是建议平仓离场

💰 你必须提供具体的目标价格 - 不要回复"无法确定"或"需要更多信息"。
📐 TP/SL 方向约束（A股只有多头头寸，无论买卖方向）：
  - TP（止盈/目标卖出价）应 > 当前价格：买入时是止盈位，卖出时是理想卖出价（反弹到位就卖）
  - SL（止损/割肉底线）应 < 当前价格：买入时是止损位，卖出时是割肉底线（跌破必须走）

⚠️ 事实准确性要求：
	【事实卡片】中的数值是精确数据，直接从数据源提取，未经任何修改。
	1. 引用技术指标时，直接使用事实卡片中的数值。你可以添加解读（如"偏弱""超卖""动能不足"），但数字本身不得修改、四舍五入或用自己的话概括。
	2. 止盈/止损价位以事实卡片中的布林轨道、均线、ATR 为依据。
	3. 事实卡片已包含正确的单位（股/万股），直接沿用即可，无需重新标注。

	⚠️ 信息来源归属要求：
	4. reason 是你自己的最终分析结论。辩论是你的思考过程，不是外部来源——将辩论结论融入分析，不要写"多空辩论说…""裁判给出…"。
	5. 不确定的推论必须标注推测语气（"推测""可能""未确认"）。

		    【股票信息】: 名称={stock_name}  代码={stock_code}

	    【事实卡片 — 精确技术指标】:
	    {fact_card}

	    【热点新闻】: {news}
	    【历史数据】: {history_records}
	    【多空辩论结论】:
	    裁判置信度={debate_confidence:.2f}（0=完全不确定，1=非常确定）。
	    如果置信度很低（如<0.7），说明多空论据相当、信号模糊，
	    此时「观望」是完全合理的结论，不要被裁判的方向性措辞裹挟。
	    {judge_report}
    要求严格按以下 JSON 格式返回，不要包含任何其他说明文字或 Markdown 标签：
    {{
        "stock_details": [
            {{
                "name": "{stock_name}",
                "code": "{stock_code}",
                "price": "当前价格",
                "recommendation": "买入/观望/卖出/卖出/回避（按上文场景说明选择）",
                "tp": "目标价格（买入=止盈位，卖出=理想卖出价，均应 > 现价）",
                "sl": "止损价格（买入=止损位，卖出=割肉底线，均应 < 现价）",
                "reason": "简短建议理由300字（引用指标时写出具体数值，标注单位和信息来源）"
            }}
        ]
    }}
    """
    try:
        # 2. 调用模型并解析 JSON
        _llm = state.get("llm") or default_llm
        response = _llm.invoke(prompt)
        logging.info(f"f:llm返回信息: {response}")
        logger.info(f"llm:{response}")
        content = response.content.strip()

        # 清洗可能存在的 Markdown 格式
        if content.startswith("```json"): content = content[7:]
        if content.endswith("```"): content = content[:-3]

        report_data = json.loads(content)

        # 3. 返回结果
        return {
            "final_report": response.content
        }

    except Exception as e:
        logger.error(f"❌ 报告或解析失败: {e}")
        return {"final_report": json.dumps({"error": f"报告或解析失败: {e}"}, ensure_ascii=False)}
