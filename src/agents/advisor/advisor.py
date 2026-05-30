import logging
from typing import Iterator

from src.agents.advisor import executor, planner, replanner, synthesizer
from src.agents.advisor.schemas import StepResult
from src.application.portfolio.portfolio_application import portfolio_app
from src.database import MySQLDatabase

logger = logging.getLogger(__name__)

MAX_TOTAL_STEPS = 12


def run_research(portfolio, db: MySQLDatabase, fast_llm,
                 max_steps: int = MAX_TOTAL_STEPS) -> list[StepResult]:
    """
    Plan-Execute-Replan 研究循环（阻塞）。
    advisor_stream 和 trader agent 共用此函数。
    工具列表在此统一构建，planner / executor / replanner 都用同一份。
    """
    from src.agents.until.tools import create_tools

    tools = create_tools(db)
    tools_dict = {t.name: t for t in tools}

    research_plan = planner.create_plan(portfolio, fast_llm, tools)
    completed: list[StepResult] = []
    remaining = list(research_plan.steps)
    total = 0

    while remaining and total < max_steps:
        step = remaining.pop(0)
        result = executor.run_step(step, tools_dict)
        completed.append(result)
        total += 1
        if remaining:
            decision = replanner.decide(remaining, result, fast_llm, tools)
            if decision.action == "replan" and decision.new_steps:
                remaining = decision.new_steps + remaining

    return completed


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
      {"type": "plan",      "content": [...]}
      {"type": "executing", "content": "..."}
      {"type": "replan",    "content": "..."}
      {"type": "token",     "content": "..."}
      {"type": "done"}
      {"type": "error",     "content": "..."}
    """
    from src.agents.agent_config import get_deepseek_v4_llm, get_deepseek_v4_llm_no_thinking
    from src.agents.until.tools import create_tools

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

        # 2. 构建工具（与 run_research 共用同一份）
        tools = create_tools(db)
        tools_dict = {t.name: t for t in tools}

        # 3. Planner
        yield {"type": "status", "content": "正在制定研究计划..."}
        plan = planner.create_plan(portfolio, fast_llm, tools)
        yield {"type": "plan", "content": [s.model_dump() for s in plan.steps]}

        # 4. Execute + Replan（streaming：逐步 yield 进度事件）
        completed: list[StepResult] = []
        remaining = list(plan.steps)
        total_executed = 0

        while remaining and total_executed < MAX_TOTAL_STEPS:
            step = remaining.pop(0)
            yield {"type": "executing", "content": step.reason}

            result = executor.run_step(step, tools_dict)
            completed.append(result)
            total_executed += 1

            if remaining:
                decision = replanner.decide(remaining, result, fast_llm, tools)
                if decision.action == "replan" and decision.new_steps:
                    yield {"type": "replan", "content": decision.reason}
                    remaining = decision.new_steps + remaining

        # 5. Synthesizer 流式输出
        yield {"type": "status", "content": "正在生成操作建议..."}
        for token in synthesizer.stream(portfolio, completed, think_llm):
            yield {"type": "token", "content": token}

        yield {"type": "done"}

    except Exception as e:
        logger.error("advisor_stream 异常: %s", e, exc_info=True)
        yield {"type": "error", "content": str(e)}
