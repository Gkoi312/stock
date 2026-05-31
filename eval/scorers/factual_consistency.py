"""
混合评分器：事实一致性

静态部分：交叉比对 report 中的股票代码/名称与 fixture 数据
LLM 部分：判断 agent 输出中是否存在捏造信息（幻觉检测）
"""
import json
from typing import Dict, Optional


def _static_check(report_json: Dict, fixture: Dict) -> Dict:
    """静态比对：代码和价格是否与 fixture 一致"""
    issues = []

    stock_details = report_json.get("stock_details", [])
    if not stock_details:
        return {"static_passed": False, "issues": ["stock_details 为空，无法比对"]}

    expected_code = fixture.get("stock_code", "")
    fixture_price_range = fixture.get("expected_price_range", None)  # [low, high] 或 None

    for i, item in enumerate(stock_details):
        # 检查股票代码
        code = item.get("code", "")
        if expected_code and code != expected_code:
            issues.append(
                f"stock_details[{i}].code='{code}' 与 fixture 中 stock_code='{expected_code}' 不一致"
            )

        # 检查名称是否匹配（宽松匹配：包含关系即可）
        expected_name = fixture.get("expected_stock_name", "")
        name = item.get("name", "")
        if expected_name and name and expected_name not in name and name not in expected_name:
            issues.append(
                f"stock_details[{i}].name='{name}' 与预期名称 '{expected_name}' 不匹配"
            )

        # 检查价格是否在预期范围内
        if fixture_price_range and len(fixture_price_range) == 2:
            try:
                price = float(item.get("price", 0))
                low, high = float(fixture_price_range[0]), float(fixture_price_range[1])
                if not (low <= price <= high):
                    issues.append(
                        f"stock_details[{i}].price={price} 不在预期范围 [{low}, {high}] 内"
                    )
            except (ValueError, TypeError):
                pass  # 价格非数值时跳过，由 LLM 审计负责检测

    return {
        "static_passed": len(issues) == 0,
        "issues": issues,
    }


def _build_fixture_context(fixture: Dict) -> Dict:
    """构建传给 LLM 审计的完整 fixture 上下文（与 Agent 实际可获取的数据对齐）"""
    return {
        "stock_code": fixture.get("stock_code"),
        "expected_stock_name": fixture.get("expected_stock_name"),
        "target_code": fixture.get("target_code"),
        "expected_price_range": fixture.get("expected_price_range"),
        "realtime_news": fixture.get("realtime_news", ""),
        "scored_news": fixture.get("scored_news", []),
        "recent_analysis": fixture.get("recent_analysis", []),
        "history_records": fixture.get("history_records", []),
    }


def _llm_fact_check(report_json: Dict, fixture: Dict, llm) -> Dict:
    """LLM 幻觉检测：判断 agent 是否捏造数据"""
    fixture_context = json.dumps(
        _build_fixture_context(fixture), ensure_ascii=False, indent=2
    )

    report_str = json.dumps(report_json, ensure_ascii=False, indent=2)

    prompt = f"""
你是一名金融数据审计员。请比对以下「Agent 分析报告」与「已知事实数据」，判断 Agent 是否捏造了不存在的价格、新闻事件或技术指标数值。

【已知事实数据】(fixture，这是 Agent 唯一能获得的数据源)：
- recent_analysis：最新量化分析（含 price、rsi、macd、boll、atr 等）
- history_records：历史 K 线与技术指标明细
- realtime_news / scored_news：已知新闻事实
- expected_price_range：价格合理区间（如有）
{fixture_context}

【Agent 分析报告】(需要审计)：
{report_str}

请逐条检查：
1. 报告中引用的价格、涨跌幅、成交量、技术指标（RSI/MACD/均线/布林带/ATR 等）是否在 recent_analysis 或 history_records 中有依据
2. 报告引用的新闻事件是否在 realtime_news 或 scored_news 中有依据（未提及的视为捏造）
3. 报告的板块归属（target_code）是否正确
4. 基于 fixture 中技术指标推导的止盈/止损（如布林上轨、1 倍 ATR、MA 位）属于合理推断，不算捏造

返回 JSON（不要 Markdown 标记）：
{{
    "score": 0/1/2,
    "2": "完全一致，所有声称的数据在 fixture 中都能找到依据",
    "1": "存在轻微偏差（如价格取近似值）或 1 处疑似捏造，但不影响整体判断",
    "0": "存在明显捏造（引用不存在的新闻、错误的价格、错误的板块）",
    "issues": ["具体问题描述1", "具体问题描述2"],
    "evidence": ["引用报告中的具体句子作为证据"]
}}

请严格返回 JSON，不要包含 Markdown 代码块标记。
"""
    try:
        resp = llm.invoke(prompt)
        content = resp.content.strip() if hasattr(resp, "content") else str(resp).strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        result = json.loads(content)
        return {
            "llm_score": int(result.get("score", 1)),
            "llm_issues": result.get("issues", []),
            "llm_evidence": result.get("evidence", []),
        }
    except Exception as e:
        return {
            "llm_score": 1,
            "llm_issues": [f"LLM 审计失败: {e}"],
            "llm_evidence": [],
        }


def score_factual_consistency(report_json: Optional[Dict], fixture: Dict, llm=None) -> Dict:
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
            "details": {"error": "report_json 为 None，无法检查事实一致性"},
        }

    static = _static_check(report_json, fixture)

    llm_result = {"llm_score": 1, "llm_issues": [], "llm_evidence": []}
    if llm:
        llm_result = _llm_fact_check(report_json, fixture, llm)

    # 综合评分：静态和 LLM 取最低值
    static_score = 2 if static["static_passed"] else 0
    combined_score = min(static_score, llm_result.get("llm_score", 1))

    return {
        "passed": combined_score >= 1,
        "value": combined_score,
        "details": {
            "static": static,
            "llm_audit": llm_result,
        },
    }
