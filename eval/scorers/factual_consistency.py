"""混合评分器：事实一致性

静态部分：交叉比对 report 中的股票代码/名称/价格/指标数值与 fixture 数据
LLM 部分：判断 agent 输出中是否存在捏造信息（幻觉检测）
"""
import json
import re
from typing import Dict, List, Optional

from . import parse_llm_json


def _collect_fixture_indicators(recent_analysis: List[Dict], history_records: List[Dict]) -> Dict[str, List[float]]:
    """从 fixture 数据中收集所有技术指标的取值范围，用于与 report 交叉比对"""
    indicators: Dict[str, List[float]] = {}

    numeric_fields = [
        "price", "rsi", "macd", "atr", "volume_ma5",
        "ma5", "ma10", "ma20", "ma60",
        "boll_upper", "boll_middle", "boll_lower",
        "volume", "open", "high", "low", "close",
    ]

    for record in list(recent_analysis) + list(history_records):
        for field in numeric_fields:
            val = record.get(field)
            if val is not None:
                try:
                    indicators.setdefault(field, []).append(float(val))
                except (ValueError, TypeError):
                    pass

    return indicators


def _check_indicators_in_text(text: str, fixture_indicators: Dict[str, List[float]], item_idx: int) -> List[str]:
    """检查 report 文本中引用的技术指标数值是否在 fixture 数据范围内"""
    issues = []

    # 中英文混合指标名称 → fixture 字段映射 + 正则模式
    # 分隔符覆盖：英文标点(:()、中文标点(：)、中文连接词(为/是/约/达到/在)
    _SEP = r"[：:(\s]*(?:为|是|约|达到|在|值)?[：:(\s]*"
    indicator_patterns = [
        ("rsi", re.compile(rf"RSI{_SEP}(\d+\.?\d*)", re.IGNORECASE)),
        ("macd", re.compile(rf"MACD{_SEP}(\-?\d+\.?\d*)", re.IGNORECASE)),
        ("atr", re.compile(rf"ATR{_SEP}(\d+\.?\d*)", re.IGNORECASE)),
        ("boll_upper", re.compile(rf"布林上轨{_SEP}(\d+\.?\d*)")),
        ("boll_middle", re.compile(rf"布林中轨{_SEP}(\d+\.?\d*)")),
        ("boll_lower", re.compile(rf"布林下轨{_SEP}(\d+\.?\d*)")),
        ("ma5", re.compile(rf"MA5{_SEP}(\d+\.?\d*)")),
        ("ma10", re.compile(rf"MA10{_SEP}(\d+\.?\d*)")),
        ("ma20", re.compile(rf"MA20{_SEP}(\d+\.?\d*)")),
        ("ma60", re.compile(rf"MA60{_SEP}(\d+\.?\d*)")),
        ("volume", re.compile(rf"(?:成交量|量能){_SEP}(\d+\.?\d*)\s*万")),
        # 额外模式：中文描述中的指标引用，如 "RSI 读数 65.3"、"MACD 为 -4.5"
        ("rsi", re.compile(r"RSI\s*(?:读数|数值|值)?[：:(\s]*(\d+\.?\d*)", re.IGNORECASE)),
        ("macd", re.compile(r"MACD\s*(?:柱线|柱|值|数值)?[：:(\s]*(\-?\d+\.?\d*)", re.IGNORECASE)),
    ]

    for field_name, pattern in indicator_patterns:
        fixture_values = fixture_indicators.get(field_name, [])
        if len(fixture_values) < 2:
            continue

        fixture_min = min(fixture_values)
        fixture_max = max(fixture_values)
        # volume 容差放宽到 15%，其他指标 8%
        tolerance = 0.15 if field_name == "volume" else 0.08

        for match in pattern.finditer(text):
            try:
                reported_val = float(match.group(1))
                allowed_min = fixture_min * (1 - tolerance)
                allowed_max = fixture_max * (1 + tolerance)
                if not (allowed_min <= reported_val <= allowed_max):
                    issues.append(
                        f"stock_details[{item_idx}].reason 中 {field_name.upper()}={reported_val} "
                        f"超出 fixture 数据范围 [{fixture_min:.2f}, {fixture_max:.2f}]（容差 {tolerance*100:.0f}%）"
                    )
            except (ValueError, TypeError):
                pass

    return issues


def _static_check(report_json: Dict, fixture: Dict) -> Dict:
    """静态比对：代码、名称、价格、TP/SL 合理性、技术指标是否与 fixture 一致"""
    issues = []

    stock_details = report_json.get("stock_details", [])
    if not stock_details:
        return {"static_passed": False, "issues": ["stock_details 为空，无法比对"]}

    expected_code = fixture.get("stock_code", "")
    expected_name = fixture.get("expected_stock_name", "")
    expected_sector = fixture.get("target_code", "")
    fixture_price_range = fixture.get("expected_price_range", None)  # [low, high] 或 None

    # 收集 fixture 中所有技术指标参考值
    recent_analysis = fixture.get("recent_analysis", [])
    history_records = fixture.get("history_records", [])
    fixture_indicators = _collect_fixture_indicators(recent_analysis, history_records)

    # fixture 最新价格
    latest_fixture_price = None
    if recent_analysis:
        try:
            latest_fixture_price = float(recent_analysis[0].get("price", None))
        except (ValueError, TypeError):
            pass

    for i, item in enumerate(stock_details):
        # ── 1. 股票代码 ──
        code = item.get("code", "")
        if expected_code and code != expected_code:
            issues.append(
                f"stock_details[{i}].code='{code}' 与 fixture 中 stock_code='{expected_code}' 不一致"
            )

        # ── 2. 股票名称（宽松匹配：包含关系即可）──
        name = item.get("name", "")
        if expected_name and name and expected_name not in name and name not in expected_name:
            issues.append(
                f"stock_details[{i}].name='{name}' 与预期名称 '{expected_name}' 不匹配"
            )

        # ── 3. 价格区间检查 ──
        if fixture_price_range and len(fixture_price_range) == 2:
            try:
                price = float(item.get("price", 0))
                low, high = float(fixture_price_range[0]), float(fixture_price_range[1])
                if not (low <= price <= high):
                    issues.append(
                        f"stock_details[{i}].price={price} 不在预期范围 [{low}, {high}] 内"
                    )
            except (ValueError, TypeError):
                pass

        # ── 4. 价格与 fixture 最新价格偏差 ──
        if latest_fixture_price is not None:
            try:
                report_price = float(item.get("price", 0))
                price_deviation = abs(report_price - latest_fixture_price)
                if price_deviation > 1.0:  # 偏差超过 1 元视为异常
                    issues.append(
                        f"stock_details[{i}].price={report_price} 与 fixture 最新价格 {latest_fixture_price} "
                        f"偏差 {price_deviation:.2f}，可能使用了错误的价格数据"
                    )
            except (ValueError, TypeError):
                pass

        # ── 5. TP/SL 合理性：根据推荐方向判断 ──
        try:
            price_val = float(item.get("price", 0))
            tp_val = float(item.get("tp", 0))
            sl_val = float(item.get("sl", 0))
            rec = item.get("recommendation", "").lower().strip()
            is_sell = rec in ("卖出", "sell")

            if tp_val and price_val and sl_val:
                if is_sell:
                    # 卖出：TP(止盈) < 当前价 < SL(止损)
                    if tp_val >= price_val:
                        issues.append(
                            f"stock_details[{i}] 卖出建议，止盈位 tp={tp_val} 应＜当前价格 price={price_val}"
                        )
                    if sl_val <= price_val:
                        issues.append(
                            f"stock_details[{i}] 卖出建议，止损位 sl={sl_val} 应＞当前价格 price={price_val}"
                        )
                else:
                    # 买入/观望：TP(止盈) > 当前价 > SL(止损)
                    if tp_val and tp_val <= price_val:
                        issues.append(
                            f"stock_details[{i}].tp={tp_val} <= price={price_val}，止盈位不应低于当前价格"
                        )
                    if sl_val and sl_val >= price_val:
                        issues.append(
                            f"stock_details[{i}].sl={sl_val} >= price={price_val}，止损位不应高于当前价格"
                        )
        except (ValueError, TypeError):
            pass

        # ── 6. 板块归属检查（如果 report 提到完全错误的板块）──
        sector_from_report = item.get("sector", "") or item.get("target_code", "")
        if expected_sector and sector_from_report and sector_from_report != expected_sector:
            issues.append(
                f"stock_details[{i}].sector='{sector_from_report}' 与 fixture 中 target_code='{expected_sector}' 不一致"
            )

        # ── 7. 技术指标数值检查（提取 reason 中引用的 RSI/MACD/ATR 等数值）──
        reason = item.get("reason", "")
        if reason and fixture_indicators:
            indicator_issues = _check_indicators_in_text(reason, fixture_indicators, i)
            issues.extend(indicator_issues)

    return {
        "static_passed": len(issues) == 0,
        "issues": issues,
        "indicators_checked": list(fixture_indicators.keys()) if fixture_indicators else [],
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
        result = parse_llm_json(resp)
        return {
            "llm_score": int(result.get("score", 1)),
            "llm_issues": result.get("issues", []),
            "llm_evidence": result.get("evidence", []),
        }
    except Exception as e:
        return {
            "llm_score": 0,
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
