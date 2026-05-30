from pydantic import BaseModel
from typing import Literal


class PlanStep(BaseModel):
    type: str   # 动态工具名，运行时从 create_tools(db) 加载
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
