"""
Agent 1 - 新闻板块 Agent
用 search_financial_news 搜今日重大新闻，
MCP 工具取板块资金流向，LLM 判断受催化板块并输出候选股。
"""
import json
import logging
from typing import List

from .schemas import DailyPickState, StockCandidate

logger = logging.getLogger(__name__)


def _get_news() -> str:
    """
    多路拼接新闻：
    1. MCP get_news_data（上证/沪深300指数，取市场面新闻）
    2. 搜索引擎补充政策/板块热点
    """
    parts = []

    # 1. MCP：用大盘指数代码拉市场新闻
    try:
        from src.infrastructure.mcp.client import get_mcp_tools
        tools = {t.name: t for t in get_mcp_tools()}
        if "get_news_data" in tools:
            for symbol in ("sh000001", "000001"):
                try:
                    result = tools["get_news_data"].invoke({"symbol": symbol})
                    text = str(result).strip()
                    if text and text != "None":
                        parts.append(text[:2000])
                        logger.info(f"[news_agent] MCP get_news_data({symbol}) 返回 {len(text)} 字符")
                        break
                except Exception:
                    continue
    except Exception as e:
        logger.warning(f"[news_agent] MCP 新闻获取失败: {e}")

    # 2. 搜索引擎：补政策/板块热点
    try:
        from src.infrastructure.search.factory import get_search_client
        client = get_search_client()
        search_text = client.search_text("今日A股政策利好 板块热点 重大新闻")
        if search_text:
            parts.append(search_text[:1500])
    except Exception as e:
        logger.warning(f"[news_agent] 搜索新闻失败: {e}")

    return "\n\n".join(parts)


def news_sector_agent(state: DailyPickState) -> dict:
    logger.info("📰 [news_agent] 开始采集新闻板块信号...")
    try:
        from src.agents.agent_config import get_deepseek_v4_llm_no_thinking
        llm = get_deepseek_v4_llm_no_thinking()

        news_text = _get_news()

        if not news_text:
            logger.warning("[news_agent] 新闻数据为空，跳过")
            return {"candidates": []}

        prompt = f"""
你是A股行业研究员，请从今日重大新闻中，识别出对A股板块有明确催化作用的事件。

【今日重大新闻】
{news_text[:3000]}

请输出受利好影响最明显的板块，并为每个板块给出1-2只代表性龙头股（A股代码6位数字）。

严格输出JSON数组，格式：
[
  {{"sector": "光伏", "catalyst": "光伏补贴政策落地", "stocks": [{{"code": "600438", "name": "通威股份"}}]}}
]
只输出JSON，不要任何解释文字。
"""
        response = llm.invoke(prompt)
        raw = response.content.strip()
        logger.info(f"[news_agent] LLM 原始返回: {raw[:300]}")
        if raw.startswith("```"):
            lines = raw.split("\n")
            raw = "\n".join(lines[1:-1])

        sector_list = json.loads(raw)

        candidates: List[StockCandidate] = []
        for item in sector_list[:4]:
            catalyst = item.get("catalyst", "")
            sector = item.get("sector", "")
            for s in item.get("stocks", [])[:2]:
                code = s.get("code", "")
                name = s.get("name", "")
                if code and name:
                    candidates.append(StockCandidate(
                        code=code,
                        name=name,
                        source="news",
                        signal=f"{sector}板块：{catalyst}",
                    ))

        logger.info(f"📰 [news_agent] 输出候选股 {len(candidates)} 只")
        return {"candidates": candidates}

    except Exception as e:
        logger.error(f"❌ [news_agent] 失败: {e}")
        return {"candidates": []}
