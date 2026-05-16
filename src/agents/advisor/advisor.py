import logging
from typing import Iterator

from src.agents.advisor import executor, planner, replanner, synthesizer
from src.agents.advisor.schemas import StepResult
from src.application.portfolio.portfolio_application import portfolio_app
from src.database import MySQLDatabase

logger = logging.getLogger(__name__)

MAX_TOTAL_STEPS = 12  # 含 replan 追加的上限


def advisor_stream(
    account_id: str,
    user_id: int,
    db: MySQLDatabase,
    model: str = "deepseek-v4",
) -> Iterator[dict]:
    """
    Plan-Execute + Replanner 流式输出。
    yield dict:
      {"type": "status",    "content": "..."}
      {"type": "plan",      "content": [...]}   # 初始计划步骤列表
      {"type": "executing", "content": "..."}   # 当前步骤描述
      {"type": "replan",    "content": "..."}   # 计划调整原因
      {"type": "token",     "content": "..."}   # 最终建议流式 token
      {"type": "done"}
      {"type": "error",     "content": "..."}
    """
    from src.agents.agent_config import (
        get_deepseek_v4_llm, get_deepseek_v4_llm_no_thinking,
        get_deepseek_llm_no_thinking,
    )

    # flash 做 Planner/Replanner，pro 做 Synthesizer
    fast_llm = get_deepseek_v4_llm_no_thinking()
    think_llm = get_deepseek_v4_llm()

    try:
        # 1. 加载持仓
        yield {"type": "status", "content": "加载持仓数据..."}
        portfolio = portfolio_app.get(account_id, user_id)
        if not portfolio:
            yield {"type": "error", "content": "未找到持仓账户，请先在持仓管理页面添加账户和持仓。"}
            return
        if not portfolio.holdings:
            yield {"type": "error", "content": "当前账户暂无持仓，请先添加持仓明细。"}
            return

        # 2. Planner
        yield {"type": "status", "content": "正在制定研究计划..."}
        plan = planner.create_plan(portfolio, fast_llm)
        yield {"type": "plan", "content": [s.model_dump() for s in plan.steps]}

        # 3. Execute + Replan 循环
        completed: list[StepResult] = []
        remaining = list(plan.steps)
        total_executed = 0

        while remaining and total_executed < MAX_TOTAL_STEPS:
            step = remaining.pop(0)
            yield {"type": "executing", "content": f"{step.reason}"}

            result = executor.run_step(step, db)
            completed.append(result)
            total_executed += 1

            # Replanner（还有后续步骤时才判断）
            if remaining:
                decision = replanner.decide(remaining, result, fast_llm)
                if decision.action == "replan" and decision.new_steps:
                    yield {"type": "replan", "content": decision.reason}
                    remaining = decision.new_steps + remaining

        # 4. Synthesizer 流式输出
        yield {"type": "status", "content": "正在生成操作建议..."}
        for token in synthesizer.stream(portfolio, completed, think_llm):
            yield {"type": "token", "content": token}

        yield {"type": "done"}

    except Exception as e:
        logger.error(f"advisor_stream 异常: {e}", exc_info=True)
        yield {"type": "error", "content": str(e)}
