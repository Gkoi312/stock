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
    lines = ["| 维度 | 得分 | 通过 |", "|------|------|------|"]
    for dim, result in scores.items():
        passed = "✅" if result.get("passed") else "❌"
        lines.append(f"| `{dim}` | {result.get('value', 'N/A')} | {passed} |")
    return "\n".join(lines)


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

    lines = [
        f"## {record.get('case_id', 'unknown')}",
        "",
        f"- **股票代码：** {record.get('stock_code', 'N/A')}",
        f"- **总分：** {record.get('total_score', 'N/A')}/{record.get('max_score', 'N/A')}",
        f"- **通过：** {'✅' if record.get('passed') else '❌'}",
        f"- **耗时：** {record.get('duration_s', 'N/A')}s",
        f"- **评分维度：** {', '.join(record.get('dimensions_run', []))}",
        "",
    ]

    if record.get("errors"):
        lines.extend(["### 错误", "", "\n".join(f"- {e}" for e in record["errors"]), ""])

    lines.extend(["### 各维度得分", "", _format_scores_table(record.get("scores", {})), ""])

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


def format_eval_report(records: List[Dict]) -> str:
    """完整评测运行的 Markdown 报告"""
    passed = sum(1 for r in records if r.get("passed"))
    lines = [
        "# 评测报告",
        "",
        f"- **用例数：** {len(records)}",
        f"- **通过：** {passed}/{len(records)}",
        f"- **时间：** {records[0].get('timestamp', '') if records else ''}",
        "",
        "---",
        "",
    ]
    for record in records:
        lines.append(format_case_report(record))
        lines.append("\n---\n")
    return "\n".join(lines)
