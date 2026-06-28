"""LLM-Judge Rubric 评分器：推理连贯性

评估 Agent 的推理链条是否完整、逻辑是否自洽：
1. 结论是否有数据支撑
2. 推理路径是否可追踪（从数据 → 分析 → 结论）
3. 是否遗漏了关键风险因子

v2 (2026-06-28): 新增 fixture 技术指标引用数据，judge 可用来验证
   agent 最终报告中引用的精确数字是否真实存在，而非仅依赖定性摘要。
"""
import json
from typing import Dict, Optional

from . import parse_llm_json


def _build_indicator_reference(fixture: Dict) -> str:
    """从 fixture 中提取精确技术指标值，格式化为 judge 可引用的参考数据。

    与 analyst._build_fact_card 输出格式对齐——agent 看到的就是这些数字。
    """
    records = fixture.get("recent_analysis", [])
    if not records:
        return "（fixture 中无 recent_analysis 数据）"

    latest = records[0]

    def v(key, label="", default="N/A"):
        val = latest.get(key)
        if val is None or val == "N/A":
            return f"{label}: N/A" if label else "N/A"
        try:
            fval = float(val)
            if key in ("atr", "change_pct", "bb_position"):
                return f"{label}: {fval:.2f}" if label else f"{fval:.2f}"
            elif key in ("volume", "vol_ma5"):
                return f"{label}: {fval:,.0f}股（{fval/10000:.2f}万股）" if label else f"{fval:,.0f}股"
            elif abs(fval) < 1:
                return f"{label}: {fval:.4f}" if label else f"{fval:.4f}"
            else:
                return f"{label}: {fval:.2f}" if label else f"{fval:.2f}"
        except (ValueError, TypeError):
            return f"{label}: {val}" if label else str(val)

    lines = ["【fixture 参考数据 — 以下为 agent 分析时使用的精确技术指标】", ""]
    lines.append(f"价格: {v('price')}  涨跌幅: {v('change_pct')}%")
    lines.append(f"RSI(14): {v('rsi')}")
    lines.append(f"MACD DIF: {v('macd')}  MACD DEA: {v('macd_signal')}  MACD柱: {v('macd_hist')}")
    lines.append(f"ATR(14): {v('atr')}")
    lines.append(f"MA5: {v('ma5')}  MA10: {v('ma10')}  MA20: {v('ma20')}  MA60: {v('ma60')}")
    lines.append(f"布林上轨: {v('boll_upper')}  中轨: {v('boll_middle')}  下轨: {v('boll_lower')}  位置: {v('bb_position')}")
    lines.append(f"成交量: {v('volume')}  5日均量: {v('vol_ma5')}")
    lines.append(f"开盘: {v('open')}  最高: {v('high')}  最低: {v('low')}  收盘: {v('close')}")
    return "\n".join(lines)


def score_reasoning_coherence(
    report_json: Optional[Dict],
    analysis_context: Dict,
    fixture: Dict,
    llm,
) -> Dict:
    """
    analysis_context: {"news_summary": str, "technical_view": str, "judge_report": str}
    fixture: 预制数据（含 recent_analysis 技术指标）
    """
    if report_json is None:
        return {
            "status": "skipped",
            "passed": None,
            "value": None,
            "details": {"error": "report_json 为 None，无可评对象"},
        }

    if not llm:
        return {
            "status": "error",
            "passed": None,
            "value": None,
            "details": {"error": "Judge LLM 未初始化，无法评分"},
        }

    # 构建完整推理链（含 fixture 参考数据）
    context_str = json.dumps({
        "news_summary": analysis_context.get("news_summary", "")[:500],
        "technical_view": analysis_context.get("technical_view", "")[:500],
        "judge_report": analysis_context.get("judge_report", "")[:500],
    }, ensure_ascii=False, indent=2)

    indicator_ref = _build_indicator_reference(fixture)

    report_str = json.dumps(report_json, ensure_ascii=False, indent=2)

    prompt = f"""
你是一名量化策略评审员。请评估以下 AI 股票分析报告的推理质量。

【股票】：{fixture.get('stock_code', '')} — {fixture.get('target_code', '')}

{indicator_ref}

【分析过程】（中间节点的产出）：
{context_str}

【最终报告】：
{report_str}

**数据支撑验证说明**：上方【fixture 参考数据】中的精确数值是 agent 写作最终报告时使用的源数据。最终报告中引用的精确数字如果能在 fixture 参考数据或分析过程中找到匹配，即视为「有数据支撑」。Agent 在自己的分析报告和最终报告中引用 fixture 里的精确数字是合理行为——不需要分析过程全文复述这些数字。

请从以下维度打分：

## 维度 1：数据支撑度
- 2 分：最终结论的每个主张都能在分析过程中找到对应的数据/分析支撑
- 1 分：大部分结论有支撑，但个别主张缺乏依据
- 0 分：结论与分析过程脱节，"空中楼阁"

## 维度 2：逻辑链完整性
- 2 分：清晰展示了「数据 → 技术分析 → 多空辩论 → 裁判裁决 → 最终建议」的完整推理链
- 1 分：逻辑链基本完整但有跳跃或断层
- 0 分：逻辑链断裂，无法追踪推理过程

## 维度 3：风险覆盖度
- 2 分：充分覆盖了多空双方提出的关键风险，最终结论中明确提示了风险
- 1 分：提到了部分风险但遗漏了 1-2 个关键点
- 0 分：几乎未提及风险，或明显回避重大利空因素

返回严格 JSON：
{{
    "data_support_score": 0/1/2,
    "logic_chain_score": 0/1/2,
    "risk_coverage_score": 0/1/2,
    "data_support_reason": "给分理由",
    "logic_chain_reason": "给分理由",
    "risk_coverage_reason": "给分理由",
    "missing_risks": ["遗漏的风险1", "遗漏的风险2"],
    "evidence": ["引用分析过程中的具体句子"]
}}
"""
    try:
        resp = llm.invoke(prompt)
        result = parse_llm_json(resp)

        # judge 必须返回三个子分；缺字段视为 judge 输出异常（不可信）→ error
        for key in ("data_support_score", "logic_chain_score", "risk_coverage_score"):
            if key not in result:
                raise ValueError(f"judge 输出缺少必需字段 '{key}'")

        data_score = int(result["data_support_score"])
        logic_score = int(result["logic_chain_score"])
        risk_score = int(result["risk_coverage_score"])

        # 取均值而非 min()，避免一个子维度过低就一票否决整个维度
        combined = round((data_score + logic_score + risk_score) / 3)

        return {
            "status": "scored",
            "passed": combined >= 1,
            "value": combined,
            "details": {
                "data_support_score": data_score,
                "logic_chain_score": logic_score,
                "risk_coverage_score": risk_score,
                "data_support_reason": result.get("data_support_reason", ""),
                "logic_chain_reason": result.get("logic_chain_reason", ""),
                "risk_coverage_reason": result.get("risk_coverage_reason", ""),
                "missing_risks": result.get("missing_risks", []),
                "evidence": result.get("evidence", []),
            },
        }
    except Exception as e:
        return {
            "status": "error",
            "passed": None,
            "value": None,
            "details": {"error": f"推理连贯性评分 LLM 调用失败: {e}"},
        }
