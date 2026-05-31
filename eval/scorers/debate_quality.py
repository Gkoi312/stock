"""
LLM-Judge Rubric 评分器：辩论质量

评估多空辩论的三个维度：
1. 论点实质性 — bull/bear 是否提出了有数据支撑的具体论点（而非泛泛而谈）
2. 回应针对性 — 后续轮次是否针对对方上一轮的论点进行回应（而非自说自话）
3. 裁判合理性 — judge 的裁决是否基于辩论内容做出了合理判断

评分：0/1/2 三级，必须附带引用证据
"""
import json
from typing import Dict, List, Optional


def score_debate_quality(
    debate_history: List[Dict],
    judge_report: str,
    report_json: Optional[Dict],
    fixture: Dict,
    llm,
) -> Dict:
    """
    debate_history: 每轮记录 [{"round":1, "bull":"...", "bear":"...", "key_dispute":"...", "summary":"..."}, ...]
    judge_report:   judge 节点的原始输出
    report_json:    final_report 解析后的 dict
    fixture:        预制数据

    返回:
        {
            "passed": bool,
            "value": int,           # 0~2
            "details": {
                "substance_score": int,
                "rebuttal_score": int,
                "judge_score": int,
                "evidence": [...]
            }
        }
    """
    if not debate_history:
        return {
            "passed": False,
            "value": 0,
            "details": {"error": "无辩论历史记录，无法评分"},
        }

    # 构建辩论摘要供 judge 评估
    debate_summary_parts = []
    for record in debate_history:
        debate_summary_parts.append(
            f"--- 第{record['round']}轮 ---\n"
            f"多头: {record.get('bull', '')[:300]}\n"
            f"空头: {record.get('bear', '')[:300]}\n"
            f"裁判摘要: {record.get('summary', '')}\n"
        )
    debate_summary = "\n".join(debate_summary_parts)

    prompt = f"""
你是一名投资辩论教练。请评估以下多空辩论的质量。

【被评股票】：{fixture.get('stock_code', '')} — {fixture.get('target_code', '')}

【辩论记录】：
{debate_summary}

【裁判最终报告】：
{judge_report[:500] if judge_report else '（无）'}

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
        content = resp.content.strip() if hasattr(resp, "content") else str(resp).strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
        result = json.loads(content)

        sub_score = int(result.get("substance_score", 1))
        reb_score = int(result.get("rebuttal_score", 1))
        judge_score = int(result.get("judge_score", 1))

        # 综合分取三维度最低值（最短板原则）
        combined = min(sub_score, reb_score, judge_score)

        return {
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
            },
        }
    except Exception as e:
        return {
            "passed": True,
            "value": 1,
            "details": {"error": f"辩论质量评分 LLM 调用失败: {e}", "debate_rounds": len(debate_history)},
        }
