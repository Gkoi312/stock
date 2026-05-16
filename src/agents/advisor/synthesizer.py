from typing import Iterator

from src.agents.advisor.prompts import SYNTHESIZER_SYSTEM, SYNTHESIZER_USER
from src.agents.advisor.schemas import StepResult
from src.domain.portfolio.entities import Portfolio


def stream(portfolio: Portfolio, results: list[StepResult], llm) -> Iterator[str]:
    from langchain_core.messages import SystemMessage, HumanMessage

    research_summary = _build_summary(results)

    messages = [
        SystemMessage(content=SYNTHESIZER_SYSTEM),
        HumanMessage(content=SYNTHESIZER_USER.format(
            portfolio_context=portfolio.to_context_text(),
            research_summary=research_summary,
        )),
    ]

    thinking_buf = ""
    in_thinking = False

    for chunk in llm.stream(messages):
        delta = chunk.content if hasattr(chunk, "content") else ""
        if not delta:
            continue

        if not in_thinking and "<think>" in delta:
            pre, _, rest = delta.partition("<think>")
            if pre:
                yield pre
            thinking_buf = rest
            in_thinking = True
            continue

        if in_thinking:
            if "</think>" in delta:
                _, _, post = delta.partition("</think>")
                in_thinking = False
                if post:
                    yield post
            else:
                thinking_buf += delta
            continue

        yield delta


def _build_summary(results: list[StepResult]) -> str:
    parts = []
    for r in results:
        header = f"【{r.step.type} | {r.step.reason}】"
        parts.append(f"{header}\n{r.data}")
    return "\n\n".join(parts)
