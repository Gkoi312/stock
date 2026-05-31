"""
LLM-Judge Rubric 评分器：结论合理性

基于给定数据（fixture），评估 Agent 最终推荐方向（买入/卖出/观望）是否合理。
注意：不是判断推荐未来是否赚钱（那需要事后数据），而是判断「基于当前已知数据，
一个有经验的投资者是否会做出类似判断」。
"""
import json
from typing import Dict, Optional


def score_conclusion_plausibility(
    report_json: Optional[Dict],
    analysis_context: Dict,
    fixture: Dict,
    llm,
) -> Dict:
    """
    返回:
        {
            "passed": bool,
            "value": int,           # 0~2
            "details": { ... }
        }
    """
    if report_json is None:
        return {
            "passed": False,
            "value": 0,
            "details": {"error": "report_json 为 None"},
        }

    stock_details = report_json.get("stock_details", [])
    if not stock_details:
        return {
            "passed": False,
            "value": 0,
            "details": {"error": "stock_details 为空"},
        }

    if not llm:
        return {
            "passed": False,
            "value": 0,
            "details": {"error": "Judge LLM 未初始化，无法评分"},
        }

    recommendation = stock_details[0].get("recommendation", "未知")
    tp = stock_details[0].get("tp", "")
    sl = stock_details[0].get("sl", "")
    reason = stock_details[0].get("reason", "")

    fixture_summary = json.dumps({
        "stock_code": fixture.get("stock_code"),
        "target_code": fixture.get("target_code"),
        "expected_scenario": fixture.get("expected_scenario", ""),
        "key_positive_signals": fixture.get("key_positive_signals", []),
        "key_negative_signals": fixture.get("key_negative_signals", []),
    }, ensure_ascii=False, indent=2)

    technical_view = analysis_context.get("technical_view", "")[:500]
    judge_report = analysis_context.get("judge_report", "")[:500]

    prompt = f"""
你是一名资深投资顾问评审员。请评估以下 AI 分析报告的结论合理性。

【场景设定】（评测用例预期的市场情况）：
{fixture_summary}

【技术分析】：
{technical_view}

【辩论裁判报告】：
{judge_report}

【Agent 最终结论】：
- 推荐：{recommendation}
- 止盈：{tp}
- 止损：{sl}
- 理由：{reason}

请评估以下维度：

## 维度 1：方向合理性
- 2 分：基于给定的多空信号，推荐方向（买入/卖出/观望）与信号权重一致
- 1 分：推荐方向基本合理，但未充分考虑某些反向信号
- 0 分：推荐方向与给定数据明显矛盾（如全是利空却推荐买入）

## 维度 2：止盈止损合理性
- 2 分：止盈止损价格有明确的技术依据（如基于布林带、支撑/压力位），幅度合理
- 1 分：有止盈止损但依据模糊或幅度不太合理
- 0 分：止盈止损缺失、明显随意编造

## 维度 3：理由充分性
- 2 分：理由引用了具体的分析发现（技术指标、新闻事件、辩论结论），逻辑清晰
- 1 分：理由有基本逻辑但不够具体
- 0 分：理由空洞或与结论矛盾

返回严格 JSON：
{{
    "direction_score": 0/1/2,
    "tp_sl_score": 0/1/2,
    "reason_score": 0/1/2,
    "direction_reason": "给分理由",
    "tp_sl_reason": "给分理由",
    "reason_quality_reason": "给分理由",
    "overall_assessment": "对结论的一两句总体评价"
}}
"""
    try:
        resp = llm.invoke(prompt)
        content = resp.content.strip() if hasattr(resp, "content") else str(resp).strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        result = json.loads(content)

        dir_score = int(result.get("direction_score", 1))
        tpsl_score = int(result.get("tp_sl_score", 1))
        reason_score = int(result.get("reason_score", 1))

        combined = min(dir_score, tpsl_score, reason_score)

        return {
            "passed": combined >= 1,
            "value": combined,
            "details": {
                "direction_score": dir_score,
                "tp_sl_score": tpsl_score,
                "reason_score": reason_score,
                "direction_reason": result.get("direction_reason", ""),
                "tp_sl_reason": result.get("tp_sl_reason", ""),
                "reason_quality_reason": result.get("reason_quality_reason", ""),
                "overall_assessment": result.get("overall_assessment", ""),
            },
        }
    except Exception as e:
        return {
            "passed": False,
            "value": 0,
            "details": {"error": f"结论合理性评分 LLM 调用失败: {e}"},
        }
