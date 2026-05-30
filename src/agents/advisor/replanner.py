import json
import logging

from src.agents.advisor.prompts import REPLANNER_SYSTEM, REPLANNER_USER
from src.agents.advisor.schemas import PlanStep, StepResult, ReplanDecision

logger = logging.getLogger(__name__)

MAX_NEW_STEPS = 3


def decide(remaining: list[PlanStep], last_result: StepResult, llm,
           tools: list | None = None) -> ReplanDecision:
    if not remaining:
        return ReplanDecision(action="continue")

    from langchain_core.messages import SystemMessage, HumanMessage
    from src.agents.advisor.planner import _tools_desc

    available = _tools_desc(tools) if tools else "（工具列表不可用）"
    remaining_desc = json.dumps(
        [s.model_dump() for s in remaining], ensure_ascii=False, indent=2
    )
    messages = [
        SystemMessage(content=REPLANNER_SYSTEM.format(available_tools=available)),
        HumanMessage(content=REPLANNER_USER.format(
            remaining_steps=remaining_desc,
            step_type=last_result.step.type,
            step_result=last_result.data[:800],
        )),
    ]

    try:
        response = llm.invoke(messages)
        raw = response.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        decision = ReplanDecision(**data)
        decision.new_steps = decision.new_steps[:MAX_NEW_STEPS]
        return decision
    except Exception as e:
        logger.warning("Replanner 解析失败，跳过调整: %s", e)
        return ReplanDecision(action="continue")
