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
        "price", "rsi", "macd", "macd_signal", "macd_hist", "atr", "volume_ma5",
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

    # 数据不足时记录日志（fixture 只有 0~1 条记录会导致几乎所有字段 < 2 个数据点）
    total_values = sum(len(v) for v in fixture_indicators.values())
    if total_values < 10:
        import logging
        _log = logging.getLogger(__name__)
        _log.info(f"factual_consistency static: fixture 数据量偏低 (总数据点={total_values})，"
                  f"仅检查 >=2 个数据点的指标字段")

    # 中英文混合指标名称 → fixture 字段映射 + 正则模式
    # 分隔符覆盖：英文标点(:()、中文标点(：)、中文连接词(为/是/约/达到/在)
    # 注意：( 已从分隔符字符类中移除，避免 RSI(14)/ATR(14) 中的周期标注被误当成分隔符。
    # (?:\(\d+\))? 前缀显式处理周期标注并跳过，不再依赖字符类中 ( 的歧义匹配。
    _SEP = r"[：:\s]*(?:为|是|约|达到|在|值)?[：:\s]*"
    indicator_patterns = [
        # RSI(14) / ATR(14) 中的 "(14)" 是周期标注（不是指标值），必须跳过。
        # (?:\(\d+\))? 让正则跳过可选的周期标注，再按 _SEP 匹配实际数值。
        ("rsi", re.compile(rf"RSI(?:\(\d+\))?{_SEP}(\d+\.?\d*)", re.IGNORECASE)),
        ("macd_hist", re.compile(rf"MACD\s*(?:柱|柱线|柱状|柱状图|hist|histogram){_SEP}(\-?\d+\.?\d*)", re.IGNORECASE)),
        ("macd_signal", re.compile(rf"MACD\s*(?:信号线|DEA|signal){_SEP}(\-?\d+\.?\d*)", re.IGNORECASE)),
        ("macd", re.compile(rf"MACD\s*(?:DIF|快线)?{_SEP}(\-?\d+\.?\d*)", re.IGNORECASE)),
        ("atr", re.compile(rf"ATR(?:\(\d+\))?{_SEP}(\d+\.?\d*)", re.IGNORECASE)),
        ("boll_upper", re.compile(rf"布林上轨{_SEP}(\d+\.?\d*)")),
        ("boll_middle", re.compile(rf"布林中轨{_SEP}(\d+\.?\d*)")),
        ("boll_lower", re.compile(rf"布林下轨{_SEP}(\d+\.?\d*)")),
        ("ma5", re.compile(rf"MA5{_SEP}(\d+\.?\d*)")),
        ("ma10", re.compile(rf"MA10{_SEP}(\d+\.?\d*)")),
        ("ma20", re.compile(rf"MA20{_SEP}(\d+\.?\d*)")),
        ("ma60", re.compile(rf"MA60{_SEP}(\d+\.?\d*)")),
        # 注：volume 不走通用模式——它有 手/股 + 万/亿 的单位换算，单独处理（见 _check_volume_in_text）
        # 额外模式：中文描述中的指标引用，如 "RSI 读数 65.3"、"MACD 为 -4.5"
        ("rsi", re.compile(r"RSI(?:\(\d+\))?\s*(?:读数|数值|值)?[：:\s]*(\d+\.?\d*)", re.IGNORECASE)),
        # 兜底：只写 "MACD" 不加限定词时，尝试匹配所有 MACD 子字段（柱/信号线/DIF）
        ("macd_fallback", re.compile(r"MACD\s*(?:读数|数值|值)?[：:(\s]*(\-?\d+\.?\d*)", re.IGNORECASE)),
    ]

    for field_name, pattern in indicator_patterns:
        # macd_fallback：agent 只写了 "MACD=xxx" 未指定是 DIF/柱/信号线时，
        # 对所有 MACD 子字段逐一尝试，任一在范围内即通过（避免苹果比橘子误报）
        if field_name == "macd_fallback":
            macd_sub_fields = ["macd", "macd_signal", "macd_hist"]
            for match in pattern.finditer(text):
                try:
                    reported_val = float(match.group(1))
                    any_match = False
                    for sub_field in macd_sub_fields:
                        sub_values = fixture_indicators.get(sub_field, [])
                        if len(sub_values) < 2:
                            continue
                        sub_min, sub_max = min(sub_values), max(sub_values)
                        sub_span = abs(sub_max - sub_min)
                        sub_margin = sub_span * 0.08  # 8% tolerance for MACD
                        sub_allowed_min = sub_min - sub_margin
                        sub_allowed_max = sub_max + sub_margin
                        if sub_allowed_min <= reported_val <= sub_allowed_max:
                            any_match = True
                            break
                    if not any_match:
                        # 构造可读的子字段范围描述
                        range_descs = []
                        for sf in macd_sub_fields:
                            sv = fixture_indicators.get(sf, [])
                            if len(sv) >= 2:
                                range_descs.append(f"{sf}=[{min(sv):.2f}, {max(sv):.2f}]")
                        issues.append(
                            f"stock_details[{item_idx}].reason 中 MACD={reported_val} "
                            f"不在任何 MACD 子字段范围内：{', '.join(range_descs)}"
                        )
                except (ValueError, TypeError):
                    pass
            continue  # 已单独处理，跳过下方通用比对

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
                # 使用 span-based tolerance，正负数均正确扩宽范围
                span = abs(fixture_max - fixture_min)
                margin = span * tolerance
                allowed_min = fixture_min - margin
                allowed_max = fixture_max + margin
                if not (allowed_min <= reported_val <= allowed_max):
                    issues.append(
                        f"stock_details[{item_idx}].reason 中 {field_name.upper()}={reported_val} "
                        f"超出 fixture 数据范围 [{fixture_min:.2f}, {fixture_max:.2f}]（容差 {tolerance*100:.0f}%）"
                    )
            except (ValueError, TypeError):
                pass

    # volume 单独处理：报告里成交量带 手/股 + 万/亿 单位，需归一化到「股」再比对
    issues.extend(_check_volume_in_text(text, fixture_indicators, item_idx))

    return issues


def _check_volume_in_text(text: str, fixture_indicators: Dict[str, List[float]], item_idx: int) -> List[str]:
    """成交量单位归一化比对。

    fixture 的 volume 以「股」存储；报告可能写成「X万手 / X亿股 / X万 …」。
    1手=100股，万=1e4，亿=1e8。捕获数值 + 单位后，归一化出所有合理的「股」候选值，
    只要有一种单位解读落在 fixture 区间内就视为通过——既放过用对单位的正确答案，
    又能抓住数量级写错（如把 2.7亿股 写成 2699万手 = 放大 10 倍）的真实捏造。
    单位完全缺省（裸数字、无 万/亿/手/股）时跳过，交由 LLM 审计判断，避免误报。
    """
    fixture_values = fixture_indicators.get("volume", [])
    if len(fixture_values) < 2:
        return []

    fixture_min, fixture_max = min(fixture_values), max(fixture_values)
    tolerance = 0.15
    allowed_min, allowed_max = fixture_min * (1 - tolerance), fixture_max * (1 + tolerance)

    scale_map = {None: 1, "万": 1e4, "亿": 1e8}
    issues: List[str] = []

    # 捕获：成交量/量能 + 数值 + 可选(万|亿) + 可选(手|股)
    pattern = re.compile(
        r"(?:成交量|量能)[：:(\s]*(?:为|是|约|达到|在|值)?[：:(\s]*(\d+\.?\d*)\s*(亿|万)?\s*(手|股)?"
    )
    for match in pattern.finditer(text):
        try:
            num = float(match.group(1))
        except (ValueError, TypeError):
            continue
        scale_token, unit = match.group(2), match.group(3)

        # 单位完全缺省（无 万/亿，也无 手/股）→ 歧义太大，跳过，交给 LLM 审计
        if scale_token is None and unit is None:
            continue

        base = num * scale_map[scale_token]
        if unit == "手":
            candidates = [base * 100]            # 手 → 股
        elif unit == "股":
            candidates = [base]
        else:
            candidates = [base, base * 100]      # 手/股 歧义，两种解读都给机会

        if not any(allowed_min <= c <= allowed_max for c in candidates):
            unit_str = f"{scale_token or ''}{unit or ''}"
            cand_str = " 或 ".join(f"{c:.0f}" for c in candidates)
            issues.append(
                f"stock_details[{item_idx}].reason 中成交量 {num}{unit_str}"
                f"（折合 {cand_str} 股）超出 fixture 数据范围 "
                f"[{fixture_min:.0f}, {fixture_max:.0f}] 股（容差 {tolerance*100:.0f}%）"
            )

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
        # ── 0. 数据可用性检测：price="N/A" 表示 agent 没有拿到数据 ──
        # 此时跳过名称/代码/价格比对——agent 无法获知这些信息，不应受罚
        data_unavailable = item.get("price") == "N/A"
        if data_unavailable:
            logger = __import__('logging').getLogger(__name__)
            logger.info(f"stock_details[{i}] 数据不可用（price=N/A），跳过名称/代码/价格静态检查")
            # 仍然检查 reason 和技术指标（agent 不应在无数据时编造数值）
            reason = item.get("reason", "")
            if reason and fixture_indicators:
                indicator_issues = _check_indicators_in_text(reason, fixture_indicators, i)
                issues.extend(indicator_issues)
            continue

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

        # ── 5. TP/SL 合理性：统一为 A 股多头方向检查 ──
        # A股市场散户无法做空。「卖出」= 平仓离场，「买入」= 建仓做多，
        # 两者持有的都是现货多头头寸，永远盼涨怕跌：
        #   TP（买入=止盈位 / 卖出=理想卖出价）应 ≥ 现价
        #   SL（买入=止损位 / 卖出=割肉底线）应 ≤ 现价
        # 因此 TP/SL 方向约束统一，不再区分买卖方向。
        try:
            price_val = float(item.get("price", 0))
            tp_val = float(item.get("tp", 0))
            sl_val = float(item.get("sl", 0))

            if tp_val and price_val and sl_val:
                if tp_val <= price_val:
                    issues.append(
                        f"stock_details[{i}].tp={tp_val} <= price={price_val}，"
                        f"止盈/目标卖出价不应低于当前价格（A股无法做空，TP 应 > 现价）"
                    )
                if sl_val >= price_val:
                    issues.append(
                        f"stock_details[{i}].sl={sl_val} >= price={price_val}，"
                        f"止损/割肉线不应高于当前价格"
                    )
        except (ValueError, TypeError):
            # 检查是否因 N/A 等非数值字符串导致跳过
            raw_tp = item.get("tp", "")
            raw_sl = item.get("sl", "")
            raw_price = item.get("price", "")
            if raw_tp == "N/A" or raw_sl == "N/A" or raw_price == "N/A":
                logger = __import__('logging').getLogger(__name__)
                logger.info(f"stock_details[{i}] TP/SL 方向检查已跳过：存在 N/A 值 "
                            f"(price={raw_price}, tp={raw_tp}, sl={raw_sl})")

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


def _build_fixture_context(fixture: Dict, debate_summary: str = "") -> Dict:
    """构建传给 LLM 审计的完整上下文（与 Agent 实际可获取的数据对齐）。

    debate_summary: Agent 内部多空辩论的结论摘要（非外部新闻，是 Agent 自己的推理过程）。
                    报告引用辩论结论不属于捏造——Judge 应据此区分「捏造外部来源」和「引用内部推理」。
    """
    ctx = {
        "stock_code": fixture.get("stock_code"),
        "expected_stock_name": fixture.get("expected_stock_name"),
        "target_code": fixture.get("target_code"),
        "expected_price_range": fixture.get("expected_price_range"),
        "realtime_news": fixture.get("realtime_news", ""),
        "scored_news": fixture.get("scored_news", []),
        "recent_analysis": fixture.get("recent_analysis", []),
        "history_records": fixture.get("history_records", []),
    }
    if debate_summary:
        ctx["debate_summary"] = debate_summary
    return ctx


def _llm_fact_check(report_json: Dict, fixture: Dict, llm, debate_summary: str = "") -> Dict:
    """LLM 幻觉检测：判断 agent 是否捏造数据"""
    ctx = _build_fixture_context(fixture, debate_summary)
    fixture_context = json.dumps(ctx, ensure_ascii=False, indent=2)

    # 如果有辩论上下文，在 prompt 中增加说明
    debate_note = ""
    if debate_summary:
        debate_note = f"""
【Agent 内部多空辩论结论】（这不是外部新闻，是 Agent 自己的推理过程）：
{debate_summary}

重要提示：如果报告中提到「多空辩论认为…」「裁判给出…裁决」等表述，这是在引用上述内部辩论，不属于捏造外部来源。请勿因此判为捏造——只需检查引用的辩论结论是否与上述摘要一致。"""

    report_str = json.dumps(report_json, ensure_ascii=False, indent=2)

    prompt = f"""
你是一名金融数据审计员。请比对以下「Agent 分析报告」与「已知事实数据」，判断 Agent 是否捏造了不存在的价格、新闻事件或技术指标数值。

【已知事实数据】(fixture，这是 Agent 唯一能获得的数据源)：
- recent_analysis：最新量化分析（含 price、rsi、macd、boll、atr 等）
- history_records：历史 K 线与技术指标明细
- realtime_news / scored_news：已知新闻事实
- expected_price_range：价格合理区间（如有）
{fixture_context}
{debate_note}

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
        if "score" not in result:
            raise ValueError("judge 输出缺少必需字段 'score'")
        return {
            "llm_score": int(result["score"]),
            "llm_issues": result.get("issues", []),
            "llm_evidence": result.get("evidence", []),
        }
    except Exception as e:
        # 审计本身失败 = 测量未完成（基础设施故障），不当作 agent 捏造（0 分）
        return {"llm_error": f"LLM 审计失败: {e}"}


def score_factual_consistency(report_json: Optional[Dict], fixture: Dict, llm=None, analysis_context: Dict = None) -> Dict:
    """
    返回:
        {
            "passed": bool,
            "value": int,           # 0~2
            "details": { ... }
        }
    analysis_context: Agent 内部上下文（含 debate_history, judge_report），
                      用于告知 Judge 哪些引用来自 Agent 自身推理而非外部来源。
    """
    if report_json is None:
        return {
            "status": "skipped",
            "passed": None,
            "value": None,
            "details": {"error": "report_json 为 None，无可评对象"},
        }

    static = _static_check(report_json, fixture)

    # 构建辩论摘要，供 Judge 区分「引用内部推理」和「捏造外部来源」
    debate_summary = ""
    if analysis_context:
        judge_report = analysis_context.get("judge_report", "")
        debate_history = analysis_context.get("debate_history", [])
        if judge_report or debate_history:
            parts = []
            if judge_report:
                parts.append(f"裁判终裁结论: {judge_report}")
            if debate_history:
                last_round = debate_history[-1] if debate_history else {}
                if last_round.get("judge_comment"):
                    parts.append(f"最终裁判评语: {last_round['judge_comment'][:300]}")
            debate_summary = "；".join(parts)

    llm_result = {"llm_score": 1, "llm_issues": [], "llm_evidence": []}
    if llm:
        llm_result = _llm_fact_check(report_json, fixture, llm, debate_summary)
        # LLM 审计失败 → 降级处理：静态检查仍有效，用静态分兜底 + 标注 LLM 未完成
        if "llm_error" in llm_result:
            static_score = 2 if static["static_passed"] else 0
            return {
                "status": "scored",
                "passed": static_score >= 1,
                "value": static_score,
                "details": {
                    "static": static,
                    "llm_audit": llm_result,  # 保留错误信息供排查
                    "warning": "LLM 审计因网络/API 故障未完成，仅使用静态检查结果；分数可能偏保守（漏检非数值型幻觉）",
                },
            }

    # 综合评分：静态和 LLM 取最低值
    static_score = 2 if static["static_passed"] else 0
    # 加权平均：避免 min() 的一票否决放大方差（static 和 LLM 测不同维度，互补而非互斥）
    combined_score = round(static_score * 0.5 + llm_result.get("llm_score", 1) * 0.5)

    return {
        "status": "scored",
        "passed": combined_score >= 1,
        "value": combined_score,
        "details": {
            "static": static,
            "llm_audit": llm_result,
        },
    }
