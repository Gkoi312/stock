import logging

from src.agents.advisor.schemas import PlanStep, StepResult

logger = logging.getLogger(__name__)


def run_step(step: PlanStep, tools_dict: dict) -> StepResult:
    """动态分发：从 tools_dict 找到对应工具并执行。"""
    try:
        if step.type not in tools_dict:
            data = (
                f"未知步骤类型 '{step.type}'，"
                f"可用工具：{', '.join(tools_dict.keys())}"
            )
        else:
            data = str(tools_dict[step.type].invoke(step.params))
    except Exception as e:
        logger.error("步骤执行失败 [%s]: %s", step.type, e)
        data = f"执行失败: {e}"
    return StepResult(step=step, data=data)
