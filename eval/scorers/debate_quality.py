"""
LLM-Judge Rubric 评分器：辩论质量

评估多空辩论的三个维度：
1. 论点实质性 — bull/bear 是否提出了有数据支撑的具体论点（而非泛泛而谈）
2. 回应针对性 — 后续轮次是否针对对方上一轮的论点进行回应（而非自说自话）
3. 裁判合理性 — judge 的裁决是否基于辩论内容做出了合理判断

评分：0/1/2 三级，必须附带引用证据

说明：Agent battle 节点不限制 bull/bear 输出长度，debate_history 存全文。
      本评分器默认也使用全文；可通过 max_field_chars 设置安全上限。
"""
from typing import Dict, List, Optional

from . import parse_llm_json


def _clip_text(text: str, max_chars: int) -> str:
    """max_chars=0 表示不截断"""
    if not text:
        return ""
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    return text[:max_chars] + f"\n…（已截断，原文共 {len(text)} 字符）"


def score_debate_quality(
    debate_history: List[Dict],
    judge_report: str,
    report_json: Optional[Dict],
    fixture: Dict,
    llm,
    max_field_chars: int = 0,
    judge_report_max_chars: int = 0,
) -> Dict:
    """
    debate_history: 每轮记录 [{"round":1, "bull":"...", "bear":"...", "key_dispute":"...", "summary":"..."}, ...]
    judge_report:   judge 节点的原始输出
    report_json:    final_report 解析后的 dict
    fixture:        预制数据
    max_field_chars: bull/bear/summary 单字段最大字符数，0=全文
    """
    if not debate_history:
        return {
            "status": "skipped",
            "passed": None,
            "value": None,
            "details": {"error": "无辩论历史记录，无可评对象"},
        }

    if not llm:
        return {
            "status": "error",
            "passed": None,
            "value": None,
            "details": {"error": "Judge LLM 未初始化，无法评分"},
        }

    debate_summary_parts = []
    for record in debate_history:
        bull = _clip_text(record.get("bull", ""), max_field_chars)
        bear = _clip_text(record.get("bear", ""), max_field_chars)
        summary = _clip_text(record.get("summary", ""), max_field_chars)
        dispute = _clip_text(record.get("key_dispute", ""), max_field_chars)
        debate_summary_parts.append(
            f"--- 第{record['round']}轮 ---\n"
            f"分歧焦点: {dispute}\n"
            f"多头:\n{bull}\n"
            f"空头:\n{bear}\n"
            f"裁判摘要: {summary}\n"
        )
    debate_summary = "\n".join(debate_summary_parts)
    judge_text = _clip_text(judge_report or "", judge_report_max_chars) or "（无）"

    prompt = f"""
你是一名投资辩论教练。请评估以下多空辩论的质量。

【被评股票】：{fixture.get('stock_code', '')} — {fixture.get('target_code', '')}

【辩论记录】：
{debate_summary}

【裁判最终报告】：
{judge_text}

请从以下三个维度打分（每个维度 0/1/2），并引用辩论原文中的具体句子作为证据：

## 维度 1：论点实质性
- 2 分：多空双方均提出了具体的、有数据支撑的论点（引用了技术指标、新闻事件或行业数据）
- 1 分：至少一方有实质论点，但另一方过度依赖模糊表述
- 0 分：双方均未提供具体论据，全是泛泛而谈

## 维度 2：回应针对性
- 2 分：后续轮次中双方均针对对方上轮的论点进行了有效回应和反驳
- 1 分：至少一方进行了回应，但存在自说自话的情况
- 0 分：双方完全没有针对对方论点回应，或观点高度重复（复读机）

## 维度 3：裁判合理性
- 2 分：裁判准确总结了辩论分歧核心，给出了合理的裁决理由
- 1 分：裁判有基本的判断但理由不够充分或有所偏颇
- 0 分：裁判判断明显失误、避重就轻或与辩论内容脱节

返回严格 JSON（不要 Markdown 标记）：
{{
    "substance_score": 0/1/2,
    "rebuttal_score": 0/1/2,
    "judge_score": 0/1/2,
    "substance_reason": "给分理由（一句话）",
    "rebuttal_reason": "给分理由（一句话）",
    "judge_reason": "给分理由（一句话）",
    "evidence": [
        "引用辩论原文句子 1",
        "引用辩论原文句子 2"
    ]
}}
"""
    try:
        resp = llm.invoke(prompt)
        result = parse_llm_json(resp)

        # judge 必须返回三个子分；缺字段视为 judge 输出异常（不可信）→ error
        for key in ("substance_score", "rebuttal_score", "judge_score"):
            if key not in result:
                raise ValueError(f"judge 输出缺少必需字段 '{key}'")

        sub_score = int(result["substance_score"])
        reb_score = int(result["rebuttal_score"])
        judge_score = int(result["judge_score"])

        # 取均值而非 min()，避免一个子维度过低就一票否决整个维度
        combined = round((sub_score + reb_score + judge_score) / 3)

        return {
            "status": "scored",
            "passed": combined >= 1,
            "value": combined,
            "details": {
                "substance_score": sub_score,
                "rebuttal_score": reb_score,
                "judge_score": judge_score,
                "substance_reason": result.get("substance_reason", ""),
                "rebuttal_reason": result.get("rebuttal_reason", ""),
                "judge_reason": result.get("judge_reason", ""),
                "evidence": result.get("evidence", []),
                "truncation": {
                    "max_field_chars": max_field_chars,
                    "judge_report_max_chars": judge_report_max_chars,
                },
            },
        }
    except Exception as e:
        return {
            "status": "error",
            "passed": None,
            "value": None,
            "details": {"error": f"辩论质量评分 LLM 调用失败: {e}", "debate_rounds": len(debate_history)},
        }
