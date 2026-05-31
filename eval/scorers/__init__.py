"""eval scorers — 各维度评分器集合"""

import json
import re


def parse_llm_json(resp) -> dict:
    """从 LLM 响应中解析 JSON，自动剥离 ```json ... ``` 等 Markdown 代码块标记。"""
    content = resp.content.strip() if hasattr(resp, "content") else str(resp).strip()
    # 剥离 Markdown 代码块
    content = re.sub(r"^```(?:json)?\s*", "", content)
    content = re.sub(r"\s*```$", "", content)
    return json.loads(content)


from .json_validity import score_json_validity
from .factual_consistency import score_factual_consistency
from .debate_quality import score_debate_quality
from .reasoning_coherence import score_reasoning_coherence
from .conclusion_plausibility import score_conclusion_plausibility

__all__ = [
    "parse_llm_json",
    "score_json_validity",
    "score_factual_consistency",
    "score_debate_quality",
    "score_reasoning_coherence",
    "score_conclusion_plausibility",
]
