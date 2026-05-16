from pydantic import BaseModel
from typing import Literal


class PlanStep(BaseModel):
    type: Literal[
        "analyze_stock",
        "get_sector_stocks",
        "search_news",
        "get_blog_insights",
        "get_financials",
    ]
    params: dict
    reason: str


class Plan(BaseModel):
    steps: list[PlanStep]


class StepResult(BaseModel):
    step: PlanStep
    data: str        # 工具返回的原始文本


class ReplanDecision(BaseModel):
    action: Literal["continue", "replan"]
    new_steps: list[PlanStep] = []
    reason: str = ""
