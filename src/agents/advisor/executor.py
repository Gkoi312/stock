import logging

from src.agents.advisor.schemas import PlanStep, StepResult

logger = logging.getLogger(__name__)


def run_step(step: PlanStep, db) -> StepResult:
    """根据步骤类型调用对应工具，返回 StepResult"""
    try:
        data = _dispatch(step, db)
    except Exception as e:
        logger.error(f"Executor 步骤执行失败 {step.type}: {e}")
        data = f"执行失败: {e}"
    return StepResult(step=step, data=data)


def _dispatch(step: PlanStep, db) -> str:
    if step.type == "analyze_stock":
        return _analyze_stock(step.params.get("stock_code", ""), db)

    if step.type == "get_sector_stocks":
        return _get_sector_stocks(step.params.get("sector_name", ""), db)

    if step.type == "search_news":
        return _search_news(step.params.get("query", ""))

    if step.type == "get_blog_insights":
        return _get_blog_insights(db, blogger_name=step.params.get("blogger_name", ""))

    if step.type == "get_financials":
        return _get_financials(step.params.get("stock_code", ""))

    return f"未知步骤类型: {step.type}"


def _analyze_stock(stock_code: str, db) -> str:
    from src.agents.until.tools import create_tools
    tools = {t.name: t for t in create_tools(db)}
    parts = []
    if "get_stock_analysis" in tools:
        parts.append(tools["get_stock_analysis"].invoke({"stock_code": stock_code}))
    if "get_stock_indicators_history" in tools:
        parts.append(tools["get_stock_indicators_history"].invoke({"stock_code": stock_code, "days": 30}))
    return "\n---\n".join(parts)


def _get_sector_stocks(sector_name: str, db) -> str:
    from src.agents.until.tools import create_tools
    tools = {t.name: t for t in create_tools(db)}
    if "get_sector_stocks" in tools:
        return tools["get_sector_stocks"].invoke({"sector_name": sector_name})
    return "工具不可用"


def _search_news(query: str) -> str:
    from src.infrastructure.search.factory import get_search_client
    return get_search_client().search_text(query)


def _get_blog_insights(db, blogger_name: str = "") -> str:
    from src.agents.until.tools import create_tools
    tools = {t.name: t for t in create_tools(db)}
    if "get_blog_insights" in tools:
        return tools["get_blog_insights"].invoke({"blogger_name": blogger_name})
    return "工具不可用"


def _get_financials(stock_code: str) -> str:
    from src.infrastructure.mcp.client import get_mcp_tools
    tools = {t.name: t for t in get_mcp_tools()}
    parts = []
    if "get_financial_metrics" in tools:
        parts.append(tools["get_financial_metrics"].invoke({"symbol": stock_code, "recent_n": 2}))
    if "get_income_statement" in tools:
        parts.append(tools["get_income_statement"].invoke({"symbol": stock_code, "recent_n": 2}))
    return "\n---\n".join(str(p) for p in parts) if parts else "MCP 服务不可用"
