import json
import logging
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from src.infrastructure.search.factory import get_search_client

logger = logging.getLogger(__name__)


class StockCodeInput(BaseModel):
    stock_code: str = Field(description="股票代码，6位数字，如 '000001' 或 '600519'")


class StockIndicatorsInput(BaseModel):
    stock_code: str = Field(description="股票代码，6位数字，如 '000001' 或 '600519'")
    days: int = Field(default=60, description="查询最近多少天的数据，默认60天")


class SectorNameInput(BaseModel):
    sector_name: str = Field(description="板块名称，如 '人工智能'、'新能源'")


class EmptyInput(BaseModel):
    pass


class SearchQueryInput(BaseModel):
    query: str = Field(description="搜索关键词，如 '贵州茅台 最新消息'、'新能源板块政策'、'A股市场情绪'")


def _fmt_analysis_row(row: dict) -> str:
    indicators = {}
    try:
        indicators = json.loads(row.get("indicators_json") or "{}")
    except Exception:
        pass

    parts = [
        f"股票: {row.get('stock_name', '')}（{row.get('stock_code', '')}）",
        f"价格: {row.get('price', 'N/A')}  涨跌幅: {row.get('change_pct', 'N/A')}%",
        f"技术评分: {row.get('tech_score', 'N/A')}  信号: {row.get('signall', 'N/A')}",
        f"仓位建议: {row.get('position', 'N/A')}  风险等级: {row.get('risk_level', 'N/A')}",
        f"分析时间: {row.get('timestamp', 'N/A')}",
    ]
    if indicators:
        ind_parts = []
        for k in ["rsi", "macd", "ma5", "ma10", "ma20", "boll_upper", "boll_lower"]:
            v = indicators.get(k)
            if v is not None:
                try:
                    ind_parts.append(f"{k.upper()}={round(float(v), 2)}")
                except Exception:
                    pass
        if ind_parts:
            parts.append("技术指标: " + "  ".join(ind_parts))
    return "\n".join(parts)


def _fmt_indicators_history(df) -> str:
    if df is None or df.empty:
        return "暂无技术指标历史数据。"

    lines = [f"共 {len(df)} 条记录，最近数据（最多10条）：\n"]
    for date, row in df.tail(10).iterrows():
        def v(col):
            val = row.get(col)
            if val is None:
                return "N/A"
            try:
                return round(float(val), 2)
            except Exception:
                return val

        lines.append(
            f"{str(date)[:10]}  "
            f"收={v('close')}  量={v('volume')}  "
            f"MA5={v('ma5')} MA10={v('ma10')} MA20={v('ma20')} MA60={v('ma60')}  "
            f"RSI={v('rsi')}  MACD={v('macd')}  "
            f"布林[{v('boll_lower')} ~ {v('boll_upper')}]  ATR={v('atr')}"
        )
    return "\n".join(lines)


def create_tools(db):
    """根据 db 实例创建工具列表"""

    def get_stock_analysis(stock_code: str) -> str:
        """查询某只股票最新一次量化分析结论，包括技术评分、信号、仓位建议和关键技术指标。"""
        try:
            rows = db.get_recent_analysis(stock_code, limit=1)
            if not rows:
                return f"未找到股票 {stock_code} 的分析记录，请确认代码是否在监控列表中。"
            return _fmt_analysis_row(rows[0])
        except Exception as e:
            logger.error(f"get_stock_analysis 失败: {e}")
            return f"查询失败: {e}"

    def get_sector_stocks(sector_name: str) -> str:
        """查询某个板块下所有个股的最新量化分析表现，用于判断板块整体强弱。"""
        try:
            rows = db.get_latest_analysis_by_sector_name(sector_name, limit=20)
            if not rows:
                return f"未找到板块「{sector_name}」下的个股分析数据，请确认板块名称是否正确。"
            lines = [f"板块「{sector_name}」共 {len(rows)} 只个股：\n"]
            for row in rows:
                lines.append(
                    f"{row.get('stock_name', '')}（{row.get('stock_code', '')}）"
                    f"  价格={row.get('price', 'N/A')}"
                    f"  涨跌={row.get('change_pct', 'N/A')}%"
                    f"  评分={row.get('tech_score', 'N/A')}"
                    f"  信号={row.get('signall', 'N/A')}"
                    f"  风险={row.get('risk_level', 'N/A')}"
                )
            return "\n".join(lines)
        except Exception as e:
            logger.error(f"get_sector_stocks 失败: {e}")
            return f"查询失败: {e}"

    def get_blog_insights() -> str:
        """获取最新博主 AI 分析观点摘要，用于了解市场情绪和博主对个股的看法。"""
        try:
            from src.agents.dataflows.news.blog_insights import get_recent_blog_insights
            result = get_recent_blog_insights(limit=5)
            return result or "暂无博主分析数据。"
        except Exception as e:
            logger.error(f"get_blog_insights 失败: {e}")
            return f"获取失败: {e}"

    def get_stock_indicators_history(stock_code: str, days: int = 60) -> str:
        """查询某只股票最近 N 天的技术指标历史，包含 MA/RSI/MACD/布林带/ATR，用于趋势分析和判断支撑压力位。"""
        try:
            df = db.get_stock_indicators_history(stock_code, days)
            if df is None or df.empty:
                return f"未找到股票 {stock_code} 最近 {days} 天的技术指标数据，请确认代码正确且已完成计算。"
            return f"股票 {stock_code} 最近 {days} 天技术指标历史：\n" + _fmt_indicators_history(df)
        except Exception as e:
            logger.error(f"get_stock_indicators_history 失败: {e}")
            return f"查询失败: {e}"

    def search_financial_news(query: str) -> str:
        """联网搜索最新金融资讯、行业政策、个股新闻、市场动态等实时信息。"""
        try:
            return get_search_client().search_text(query)
        except Exception as e:
            logger.error(f"search_financial_news 失败: {e}")
            return f"搜索失败: {e}"

    return [
        StructuredTool.from_function(
            func=get_stock_analysis,
            name="get_stock_analysis",
            description="查询某只股票最新量化分析结论（技术评分、买卖信号、仓位建议、技术指标）。输入6位股票代码。",
            args_schema=StockCodeInput,
        ),
        StructuredTool.from_function(
            func=get_sector_stocks,
            name="get_sector_stocks",
            description="查询某个板块下所有个股的最新量化分析表现，判断板块整体强弱。输入板块名称，如「人工智能」「新能源」。",
            args_schema=SectorNameInput,
        ),
        StructuredTool.from_function(
            func=get_blog_insights,
            name="get_blog_insights",
            description="获取最新博主 AI 分析观点摘要，了解市场情绪和博主对个股的看法。无需参数。",
            args_schema=EmptyInput,
        ),
        StructuredTool.from_function(
            func=get_stock_indicators_history,
            name="get_stock_indicators_history",
            description=(
                "查询某只股票最近 N 天的技术指标历史数据，包含 MA5/MA10/MA20/MA60、RSI、MACD、布林带上下轨、ATR，"
                "适合分析价格趋势、超买超卖状态、支撑压力位。输入6位股票代码和天数。"
            ),
            args_schema=StockIndicatorsInput,
        ),
        StructuredTool.from_function(
            func=search_financial_news,
            name="search_financial_news",
            description=(
                "联网搜索最新金融资讯、行业政策、个股新闻、市场动态等实时信息。"
                "适合查询近期发生的事件、政策变动、公司公告等本地数据库没有的内容。"
            ),
            args_schema=SearchQueryInput,
        ),
        *_load_mcp_tools(),
    ]


def _load_mcp_tools() -> list:
    try:
        from src.infrastructure.mcp.client import get_mcp_tools
        return get_mcp_tools()
    except Exception as e:
        logger.warning(f"MCP 工具加载跳过: {e}")
        return []
