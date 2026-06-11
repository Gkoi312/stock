"""
评测结果可读化输出 — 生成 Markdown 报告，便于人工查阅。
"""

import json
from typing import Any, Dict, List


def _md(text: Any) -> str:
    """确保输出为字符串，保留真实换行"""
    if text is None:
        return ""
    return str(text).strip()


def _format_scores_table(scores: Dict[str, Dict]) -> str:
    lines = ["| 维度 | 状态 | 得分 | 判定 |", "|------|------|------|------|"]
    for dim, result in scores.items():
        status = result.get("status", "scored")
        if status == "error":
            verdict, value = "⚠️ ERROR", "—"
        elif status == "skipped":
            verdict, value = "➖ SKIP", "—"
        else:
            verdict = "✅" if result.get("passed") else "❌"
            value = result.get("value", "N/A")
        lines.append(f"| `{dim}` | {status} | {value} | {verdict} |")
    return "\n".join(lines)


def _format_metrics(metrics: Dict) -> str:
    """operational metrics 块（与正确性分数分开展示）"""
    if not metrics:
        return "_（无 metrics）_\n"
    cost = metrics.get("est_cost_cny")
    cost_s = f"¥{cost:.4f}" if cost is not None else "N/A"
    return (
        f"- **辩论轮数：** {metrics.get('debate_rounds', 'N/A')}\n"
        f"- **LLM 调用次数：** {metrics.get('llm_calls', 'N/A')}\n"
        f"- **Token：** {metrics.get('total_tokens', 'N/A')} "
        f"(in={metrics.get('prompt_tokens', 'N/A')}, out={metrics.get('completion_tokens', 'N/A')})\n"
        f"- **估算成本：** {cost_s}（模型 {metrics.get('model', 'N/A')}）\n"
        f"- **耗时：** {metrics.get('duration_s', 'N/A')}s\n"
    )


def _format_debate_history(debate_history: List[Dict]) -> str:
    if not debate_history:
        return "_（无辩论记录）_\n"
    parts = []
    for record in debate_history:
        rnd = record.get("round", "?")
        parts.append(f"### 第 {rnd} 轮\n")
        if record.get("key_dispute"):
            parts.append(f"**分歧焦点：** {_md(record['key_dispute'])}\n")
        parts.append(f"#### 多头\n\n{_md(record.get('bull'))}\n")
        parts.append(f"#### 空头\n\n{_md(record.get('bear'))}\n")
        if record.get("summary"):
            parts.append(f"#### 裁判摘要\n\n{_md(record['summary'])}\n")
    return "\n".join(parts)


def _format_trace(trace: List[Dict]) -> str:
    if not trace:
        return "_（无 trace）_\n"
    lines = []
    for i, item in enumerate(trace, 1):
        event = item.get("event_type", "")
        summary = _md(item.get("payload_summary", ""))
        if event == "ai_chunk" and len(summary) > 200:
            summary = summary[:200] + "…"
        lines.append(f"{i}. **{event}** — {summary}")
    return "\n".join(lines) + "\n"


def format_case_report(record: Dict) -> str:
    """单个 case 的 Markdown 报告"""
    ctx = record.get("analysis_context") or {}
    result = record.get("result_json") or {}
    stock = (result.get("stock_details") or [{}])[0] if result else {}

    passed = record.get("passed")
    verdict = "✅ PASS" if passed is True else ("❌ FAIL" if passed is False else "⚠️ INVALID")

    lines = [
        f"## {record.get('case_id', 'unknown')}",
        "",
        f"- **股票代码：** {record.get('stock_code', 'N/A')}",
        f"- **判定：** {verdict}（case_status={record.get('case_status', 'N/A')}）",
        f"- **总分：** {record.get('total_score', 'N/A')}/{record.get('max_score', 'N/A')}",
        f"- **评分维度：** {', '.join(record.get('dimensions_run', []))}",
        "",
    ]

    if record.get("errors"):
        lines.extend(["### 错误", "", "\n".join(f"- {e}" for e in record["errors"]), ""])

    lines.extend(["### 各维度得分", "", _format_scores_table(record.get("scores", {})), ""])
    lines.extend(["### 运行指标（metrics）", "", _format_metrics(record.get("metrics", {})), ""])

    if stock:
        lines.extend([
            "### 最终建议",
            "",
            f"- **推荐：** {stock.get('recommendation', 'N/A')}",
            f"- **价格：** {stock.get('price', 'N/A')}",
            f"- **止盈：** {stock.get('tp', 'N/A')}",
            f"- **止损：** {stock.get('sl', 'N/A')}",
            "",
            "#### 理由",
            "",
            _md(stock.get("reason")),
            "",
        ])

    lines.extend(["### 新闻分析", "", _md(ctx.get("news_summary")), ""])
    lines.extend(["### 技术分析", "", _md(ctx.get("technical_view")), ""])
    lines.extend(["### 裁判报告", "", _md(ctx.get("judge_report")), ""])
    lines.extend(["### 多空辩论", "", _format_debate_history(ctx.get("debate_history", [])), ""])

    lines.extend(["### 执行 Trace（摘要）", "", _format_trace(record.get("trace", []))])

    score_details = record.get("scores", {})
    if score_details:
        lines.append("### 评分详情（JSON）")
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(score_details, ensure_ascii=False, indent=2))
        lines.append("```")
        lines.append("")

    return "\n".join(lines)


def format_summary_report(records: List[Dict]) -> str:
    """精简版评测摘要 — 只含股票、得分、指标、推荐和理由，不含辩论原文和 trace"""

    n_pass = sum(1 for r in records if r.get("passed") is True)
    n_fail = sum(1 for r in records if r.get("passed") is False)
    n_invalid = sum(1 for r in records if r.get("passed") is None)

    agent_model = records[0].get("agent_model", "?") if records else "?"
    judge_model = records[0].get("judge_model", "?") if records else "?"
    lines = [
        "# 评测摘要",
        "",
        f"- **用例数：** {len(records)}",
        f"- **Agent 模型：** {agent_model}",
        f"- **Judge 模型：** {judge_model}",
        f"- **判定：** ✅ {n_pass} PASS / ❌ {n_fail} FAIL / ⚠️ {n_invalid} INVALID",
        f"- **时间：** {records[0].get('timestamp', '') if records else ''}",
        "",
        "---",
        "",
    ]

    # ── 全局汇总表 ──
    lines.extend([
        "## 汇总表",
        "",
        "| Case | 股票 | 推荐 | 总分 | JSON | Fact | Debate | Reason | Concl | tokens | ¥ | 耗时 |",
        "|------|------|------|------|------|------|--------|--------|--------|--------|-----|------|",
    ])
    for r in records:
        case_id = r.get("case_id", "?")
        result = r.get("result_json") or {}
        stock = (result.get("stock_details") or [{}])[0] if result else {}
        name = stock.get("name", "") or "?"
        rec = stock.get("recommendation", "?")
        total = f"{r.get('total_score', '?')}/{r.get('max_score', '?')}"
        verdict = "✅" if r.get("passed") is True else ("❌" if r.get("passed") is False else "⚠️")

        scores = r.get("scores", {})
        def _sv(dim):
            s = scores.get(dim, {})
            if s.get("status") != "scored":
                return {"error": "⚠️", "skipped": "➖"}.get(s.get("status"), "—")
            return str(s.get("value", "?"))
        json_s = _sv("json_validity")
        fact_s = _sv("factual_consistency")
        debate_s = _sv("debate_quality")
        reason_s = _sv("reasoning_coherence")
        concl_s = _sv("conclusion_plausibility")

        m = r.get("metrics") or {}
        tokens = m.get("total_tokens")
        tokens_s = f"{tokens/1000:.1f}k" if tokens else "—"
        cost = m.get("est_cost_cny")
        cost_s = f"¥{cost:.3f}" if cost is not None else "—"
        dur = f"{r.get('duration_s', '?')}s"

        lines.append(
            f"| {case_id[:30]} | {name} | **{rec}** | {verdict} {total} | "
            f"{json_s} | {fact_s} | {debate_s} | {reason_s} | {concl_s} | "
            f"{tokens_s} | {cost_s} | {dur} |"
        )
    lines.append("")

    # ── 维度汇总 ──
    lines.extend([
        "## 维度汇总",
        "",
        "| 维度 | 均值 | 通过率 | 异常 |",
        "|------|------|--------|------|",
    ])
    ALL_DIMS = [
        "json_validity", "factual_consistency", "debate_quality",
        "reasoning_coherence", "conclusion_plausibility",
    ]
    for dim in ALL_DIMS:
        dim_results = [r.get("scores", {}).get(dim) for r in records if dim in r.get("scores", {})]
        dim_results = [d for d in dim_results if d]
        scored = [d for d in dim_results if d.get("status", "scored") == "scored"]
        n_err = sum(1 for d in dim_results if d.get("status") == "error")
        n_skip = sum(1 for d in dim_results if d.get("status") == "skipped")
        if scored:
            avg = sum(d["value"] for d in scored) / len(scored)
            passed_count = sum(1 for d in scored if d.get("passed"))
            extra = f"⚠️err={n_err} ➖skip={n_skip}" if (n_err + n_skip) else ""
            lines.append(f"| `{dim}` | {avg:.2f} | {passed_count}/{len(scored)} | {extra} |")
        else:
            lines.append(f"| `{dim}` | — | — | ⚠️err={n_err} ➖skip={n_skip} |")
    lines.append("")

    # ── 各 case 摘要 ──
    lines.extend(["## 各 Case 详情", ""])
    for r in records:
        case_id = r.get("case_id", "?")
        stock_code = r.get("stock_code", "?")
        result = r.get("result_json") or {}
        stock = (result.get("stock_details") or [{}])[0] if result else {}
        passed = r.get("passed")
        verdict = "✅ PASS" if passed is True else ("❌ FAIL" if passed is False else "⚠️ INVALID")

        lines.extend([
            f"### {case_id} — {stock_code}",
            "",
            f"**判定：** {verdict} | "
            f"**总分：** {r.get('total_score', '?')}/{r.get('max_score', '?')} | "
            f"**状态：** {r.get('case_status', '?')}",
            "",
        ])

        # 推荐和理由
        if stock:
            lines.extend([
                f"- **推荐：** {stock.get('recommendation', 'N/A')}",
                f"- **价格：** {stock.get('price', 'N/A')}",
                f"- **止盈：** {stock.get('tp', 'N/A')}",
                f"- **止损：** {stock.get('sl', 'N/A')}",
                f"- **理由：** {_md(stock.get('reason', ''))[:300]}",
                "",
            ])

        # 维度得分
        scores = r.get("scores", {})
        if scores:
            lines.append("| 维度 | 状态 | 得分 |")
            lines.append("|------|------|------|")
            for dim, s in scores.items():
                status = s.get("status", "?")
                if status == "scored":
                    icon = "✅" if s.get("passed") else "❌"
                    val = str(s.get("value", "?"))
                elif status == "error":
                    icon, val = "⚠️", "—"
                else:
                    icon, val = "➖", "—"
                lines.append(f"| `{dim}` | {icon} | {val} |")
            lines.append("")

        # 运行指标
        m = r.get("metrics") or {}
        lines.append(_format_metrics(m))

        # 错误
        if r.get("errors"):
            lines.append("**错误：**")
            for e in r["errors"]:
                lines.append(f"- {e}")
            lines.append("")

        lines.append("---\n")

    return "\n".join(lines)


def format_eval_report(records: List[Dict]) -> str:
    """完整评测运行的 Markdown 报告"""
    n_pass = sum(1 for r in records if r.get("passed") is True)
    n_fail = sum(1 for r in records if r.get("passed") is False)
    n_invalid = sum(1 for r in records if r.get("passed") is None)
    agent_model = records[0].get("agent_model", "?") if records else "?"
    judge_model = records[0].get("judge_model", "?") if records else "?"
    lines = [
        "# 评测报告",
        "",
        f"- **用例数：** {len(records)}",
        f"- **Agent 模型：** {agent_model}",
        f"- **Judge 模型：** {judge_model}",
        f"- **判定：** ✅ {n_pass} PASS / ❌ {n_fail} FAIL / ⚠️ {n_invalid} INVALID",
        f"- **说明：** INVALID = 评测未完成（如 judge 调用失败/agent 崩溃），已排除出通过率",
        f"- **时间：** {records[0].get('timestamp', '') if records else ''}",
        "",
        "---",
        "",
    ]
    for record in records:
        lines.append(format_case_report(record))
        lines.append("\n---\n")
    return "\n".join(lines)
