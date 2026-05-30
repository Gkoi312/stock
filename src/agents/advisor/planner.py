import json
import logging

from src.agents.advisor.prompts import PLANNER_SYSTEM, PLANNER_USER
from src.agents.advisor.schemas import Plan, PlanStep
from src.domain.portfolio.entities import Portfolio

logger = logging.getLogger(__name__)


def create_plan(portfolio: Portfolio, llm, tools: list) -> Plan:
    from langchain_core.messages import SystemMessage, HumanMessage

    available = _tools_desc(tools)
    messages = [
        SystemMessage(content=PLANNER_SYSTEM.format(available_tools=available)),
        HumanMessage(content=PLANNER_USER.format(
            portfolio_context=portfolio.to_context_text()
        )),
    ]
    response = llm.invoke(messages)
    try:
        raw = response.content.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        steps = [PlanStep(**s) for s in data.get("steps", [])]
        return Plan(steps=steps[:8])
    except Exception as e:
        logger.error("Planner 解析失败: %s，原始内容: %s", e, response.content)
        return _fallback_plan(portfolio, tools)


def _fallback_plan(portfolio: Portfolio, tools: list) -> Plan:
    tool_names = {t.name for t in tools}
    steps = []
    if "get_stock_analysis" in tool_names:
        steps += [
            PlanStep(type="get_stock_analysis", params={"stock_code": h.stock_code},
                     reason=f"分析持仓股 {h.stock_name}")
            for h in portfolio.holdings
        ]
    if "get_blog_insights" in tool_names:
        steps.append(PlanStep(type="get_blog_insights", params={}, reason="获取博主市场观点"))
    if "search_financial_news" in tool_names:
        steps.append(PlanStep(type="search_financial_news", params={"query": "A股市场热点"},
                              reason="搜索当前市场热点"))
    return Plan(steps=steps[:8])


def _tools_desc(tools: list) -> str:
    lines = []
    for t in tools:
        first_sentence = t.description.split("。")[0]
        # 从 schema 提取参数名
        try:
            params = list(t.args_schema.model_fields.keys())
            params_str = ", ".join(params) if params else "无"
        except Exception:
            params_str = "见描述"
        lines.append(f"- {t.name}（参数：{params_str}）：{first_sentence}")
    return "\n".join(lines)
