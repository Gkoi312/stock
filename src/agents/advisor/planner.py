import json
import logging

from src.agents.advisor.prompts import PLANNER_SYSTEM, PLANNER_USER
from src.agents.advisor.schemas import Plan, PlanStep
from src.domain.portfolio.entities import Portfolio

logger = logging.getLogger(__name__)


def create_plan(portfolio: Portfolio, llm) -> Plan:
    from langchain_core.messages import SystemMessage, HumanMessage

    messages = [
        SystemMessage(content=PLANNER_SYSTEM),
        HumanMessage(content=PLANNER_USER.format(
            portfolio_context=portfolio.to_context_text()
        )),
    ]
    response = llm.invoke(messages)
    try:
        raw = response.content.strip()
        # 去掉 markdown 代码块包裹
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        steps = [PlanStep(**s) for s in data.get("steps", [])]
        # 强制上限 8 步
        return Plan(steps=steps[:8])
    except Exception as e:
        logger.error(f"Planner 解析失败: {e}，原始内容: {response.content}")
        # fallback：至少分析每只持仓股
        steps = [
            PlanStep(type="analyze_stock", params={"stock_code": h.stock_code}, reason=f"持仓股 {h.stock_name}")
            for h in portfolio.holdings
        ] + [PlanStep(type="get_blog_insights", params={}, reason="获取博主市场观点")]
        return Plan(steps=steps[:8])
