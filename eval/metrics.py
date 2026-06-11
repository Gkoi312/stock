"""
Operational metrics —— 与正确性评分正交的运行指标。

刻意与 scores 分离：这些是「成本/效率」信号（token、花费、辩论轮数、耗时），
不参与 pass/fail 判定，只作为独立观测量写入 record["metrics"]。

token 用量通过包装 ChatOpenAI.invoke 在 env adapter 处累加（见 env/adapter.py），
本模块只负责计数容器、成本换算与最终组装。
"""
from typing import Any, Dict, Optional


class TokenMeter:
    """累加一次评测运行中所有 LLM 调用的 token 用量。

    用法：env adapter 包装 ChatOpenAI.invoke，对每个返回的 AIMessage 调用 tally()。
    """

    def __init__(self) -> None:
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.total_tokens = 0

    def tally(self, result: Any) -> None:
        """从一次 LLM 返回结果中提取 token 用量并累加。

        优先用 LangChain 标准化的 `usage_metadata`，回退到 `response_metadata.token_usage`。
        取不到（如 Gemini 走不同类、或老版本）则只计调用数，不污染 token 计数。
        """
        self.calls += 1

        usage = getattr(result, "usage_metadata", None)
        if usage:
            self.input_tokens += int(usage.get("input_tokens", 0) or 0)
            self.output_tokens += int(usage.get("output_tokens", 0) or 0)
            self.total_tokens += int(usage.get("total_tokens", 0) or 0)
            return

        meta = getattr(result, "response_metadata", None) or {}
        tu = meta.get("token_usage") or meta.get("usage") or {}
        if tu:
            self.input_tokens += int(tu.get("prompt_tokens", 0) or 0)
            self.output_tokens += int(tu.get("completion_tokens", 0) or 0)
            self.total_tokens += int(
                tu.get("total_tokens", 0)
                or (tu.get("prompt_tokens", 0) + tu.get("completion_tokens", 0))
                or 0
            )

    def as_dict(self) -> Dict[str, int]:
        return {
            "llm_calls": self.calls,
            "prompt_tokens": self.input_tokens,
            "completion_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


def compute_cost(meter: TokenMeter, model: Optional[str], pricing: Dict) -> Optional[float]:
    """按 config.pricing 表换算估算成本（CNY）。

    pricing 形如 {model_name: {"input_per_1m": x, "output_per_1m": y}}。
    缺该模型价格则返回 None（而非 0，避免「免费」的错觉）。
    """
    if not model or not pricing:
        return None
    rate = pricing.get(model)
    if not rate:
        return None
    in_rate = float(rate.get("input_per_1m", 0) or 0)
    out_rate = float(rate.get("output_per_1m", 0) or 0)
    cost = (meter.input_tokens / 1_000_000) * in_rate + (
        meter.output_tokens / 1_000_000
    ) * out_rate
    return round(cost, 4)


def assemble_metrics(
    meter: TokenMeter,
    analysis_context: Dict,
    duration_s: Optional[float],
    model: Optional[str],
    pricing: Dict,
) -> Dict:
    """组装单个 case 的 operational metrics 块。"""
    debate_history = (analysis_context or {}).get("debate_history", []) or []
    return {
        "duration_s": duration_s,
        "debate_rounds": len(debate_history),
        "model": model,
        **meter.as_dict(),
        "est_cost_cny": compute_cost(meter, model, pricing),
    }
