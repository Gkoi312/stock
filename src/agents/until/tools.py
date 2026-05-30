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


class BlogInsightsInput(BaseModel):
    blogger_name: str = Field(default="", description="博主名称，留空表示返回所有博主")


class SignalQueryInput(BaseModel):
    signal: str = Field(description="信号类型，如 STRONG_BUY / BUY / SELL / STRONG_SELL / HOLD")
    limit: int = Field(default=20, description="返回条数，默认20")


class TopScoreInput(BaseModel):
    limit: int = Field(default=20, description="返回条数，默认20")
    signal_filter: str = Field(default="", description="可选信号过滤，如 BUY，留空返回所有信号")


class SearchQueryInput(BaseModel):
    query: str = Field(description="搜索关键词，如 '贵州茅台 最新消息'、'新能源板块政策'、'A股市场情绪'")


class ConceptsInput(BaseModel):
    concepts: str = Field(description="逗号分隔的模糊概念关键词，如 'AI算力,新能源' 或 '半导体'")


class NewsImpactInput(BaseModel):
    text: str = Field(description="要分析的新闻标题或正文，支持单条或多条（用换行分隔）")
    sector_days: int = Field(default=7, description="查询板块近几天的情感因子，默认7天")
    save: bool = Field(default=False, description="是否将分析结果写入数据库，默认不入库")


class SqlQueryInput(BaseModel):
    sql: str = Field(description=(
        "只允许 SELECT 语句，可查询以下表：\n"
        "- technical_indicators: 股票每日价格与技术指标（stock_code, calc_date, open, high, low, close, volume, ma5/10/20/60, rsi, macd, boll等）\n"
        "- analysis_results: 量化分析结论（stock_code, stock_name, signal, tech_score, risk_level, timestamp）\n"
        "- sectors: 板块基本信息（sector_num, sector_name, sector_code）\n"
        "- stock_sector_mapping: 股票板块映射（stock_code, stock_name, sector_num, sector_name）\n"
        "- monitored_stocks: 自选股（stock_code, stock_name）\n"
        "- hot_news: 新闻原文（id, title, source, created_at）\n"
        "- news_sentiment_analysis: 新闻情感分析（news_id, sentiment_label, sentiment_score, sentiment_value, event_type, impact_level）\n"
        "- blog_posts: 博主帖子（blogger_name, post_date, opinion_summary, ai_content）\n"
        "- blog_bullish_stocks: 博主看多股票（stock_code, stock_name, blogger_name, mentioned_at）\n"
        "- ai_daily_picks: AI每日选股（stock_code, stock_name, reason, pick_date）\n"
    ))


class StockPriceInput(BaseModel):
    stock_code: str = Field(description="股票代码，6位数字，如 '000001' 或 '600519'")
    days: int = Field(default=10, description="查询最近多少个交易日的价格数据，默认10日")


class DailyPickInput(BaseModel):
    days: int = Field(default=3, description="查询最近多少天的 AI 荐股记录，默认3天")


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

    def get_blog_insights(blogger_name: str = "") -> str:
        """获取最近3天博主的 AI 分析摘要，可按博主名过滤，留空返回所有博主。"""
        try:
            from datetime import datetime, timedelta
            from src.db.engine import get_db_session
            from src.db.mappers.blog_mapper import BlogPostMapper

            mapper = BlogPostMapper()
            since = datetime.now() - timedelta(days=3)
            with get_db_session() as session:
                posts = mapper.get_recent_analyzed(session, since_date=since, limit=30)

            if not posts:
                return "暂无最近3天的博主分析数据。"

            lines = []
            for post in posts:
                blogger = (post.get("blogger_name") or "未知").strip()
                ai_content = (post.get("ai_content") or "").strip()
                if not ai_content:
                    continue
                if blogger_name and blogger_name not in blogger:
                    continue
                ts = post.get("post_date")
                try:
                    date_str = ts.strftime("%m-%d %H:%M") if hasattr(ts, "strftime") else str(ts)[:16]
                except Exception:
                    date_str = ""
                snippet = ai_content[:500] + ("…" if len(ai_content) > 500 else "")
                lines.append(f"[{blogger} {date_str}] {snippet}")
                if len(lines) >= 8:
                    break

            return "\n\n".join(lines) if lines else f"暂无{'「' + blogger_name + '」' if blogger_name else ''}的博主分析数据。"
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

    def query_stocks_by_signal(signal: str, limit: int = 20) -> str:
        """按买卖信号查询个股量化分析结果，返回符合该信号的股票列表及评分。
        signal 可选值：STRONG_BUY / BUY / HOLD / SELL / STRONG_SELL"""
        try:
            from src.db.engine import get_db_session
            from src.db.mappers.analysis_mapper import AnalysisMapper
            mapper = AnalysisMapper()
            with get_db_session() as session:
                rows = mapper.get_latest_by_signal(session, signal.upper(), limit=limit)
            if not rows:
                return f"当前没有信号为 {signal} 的股票。"
            lines = [
                f"{r.stock_code} {r.stock_name}  评分:{r.tech_score}  风险:{r.risk_level}  价格:{r.price}"
                for r in rows
            ]
            return f"信号【{signal}】股票共 {len(lines)} 只（按评分降序）：\n" + "\n".join(lines)
        except Exception as e:
            logger.error(f"query_stocks_by_signal 失败: {e}")
            return f"查询失败: {e}"

    def get_stocks_by_concepts(concepts: str) -> str:
        """根据一个或多个模糊概念/板块关键词，返回「板块-股票代码-股票名称」列表，每个板块取成交量最高的前3只。"""
        concept_list = [c.strip() for c in concepts.split(",") if c.strip()]
        if not concept_list:
            return "请提供至少一个概念关键词"
        try:
            from src.db.engine import get_db_session
            from src.db.mappers.sector_mapper import SectorMapper
            from src.agents.agent_config import get_deepseek_v4_llm_no_thinking
            mapper = SectorMapper()

            # 1. 拉全量板块名
            with get_db_session() as session:
                all_sectors = mapper.get_all_sector_names(session)

            # 2. LLM 语义匹配
            llm = get_deepseek_v4_llm_no_thinking()
            prompt = f"""你是A股板块分类专家。根据用户输入的概念关键词，从下列板块名称中找出语义相关的板块。

用户输入概念：{concepts}

全量板块列表（共{len(all_sectors)}个）：
{chr(10).join(all_sectors)}

要求：
- 只返回板块名称，每行一个，不要编号和解释
- 语义相关即可，不要求完全匹配，如"芯片"匹配"半导体"、"集成电路"
- 最多返回10个最相关的板块
- 若无相关板块，返回空"""
            resp = llm.invoke(prompt)
            matched = [
                line.strip() for line in resp.content.strip().splitlines()
                if line.strip() and line.strip() in set(all_sectors)
            ]
            if not matched:
                return f"未找到与「{concepts}」语义相关的板块"

            # 3. 按匹配到的板块查个股
            with get_db_session() as session:
                rows = mapper.get_top_stocks_by_concepts(session, matched, top_n=3)
        except Exception as e:
            logger.error(f"get_stocks_by_concepts 失败: {e}")
            return f"查询失败: {e}"

        if not rows:
            return f"未找到与「{concepts}」匹配的板块"

        sector_map: dict = {}
        for row in rows:
            sector_map.setdefault(row["sector_name"], []).append(
                f"{row['stock_code']} {row['stock_name']}"
            )
        lines = [
            f"板块：{sname} | " + "、".join(stocks)
            for sname, stocks in sector_map.items()
        ]
        return "\n".join(lines)

    def query_top_score_stocks(limit: int = 20, signal_filter: str = "") -> str:
        """按技术评分从高到低查询个股量化分析结果，可选按信号过滤。"""
        try:
            from src.db.engine import get_db_session
            from src.db.mappers.analysis_mapper import AnalysisMapper
            mapper = AnalysisMapper()
            with get_db_session() as session:
                rows = mapper.get_top_by_score(
                    session,
                    limit=limit,
                    signal_filter=signal_filter.upper() if signal_filter else None,
                )
            if not rows:
                return "暂无量化分析数据。"
            lines = [
                f"{r.stock_code} {r.stock_name}  评分:{r.tech_score}  信号:{r.signal}  风险:{r.risk_level}  价格:{r.price}"
                for r in rows
            ]
            title = f"技术评分 TOP{len(lines)}"
            if signal_filter:
                title += f"（信号:{signal_filter}）"
            return f"{title}：\n" + "\n".join(lines)
        except Exception as e:
            logger.error(f"query_top_score_stocks 失败: {e}")
            return f"查询失败: {e}"

    def analyze_news_impact(text: str, sector_days: int = 7, save: bool = False) -> str:
        """
        对新闻文本做情感分析+事件抽取+板块关联，返回结果摘要。
        save=False（默认）：纯分析不入库，适合对话工具调用；
        save=True：同时写入 hot_news / news_sentiment_analysis 表，适合数据沉淀。
        """
        try:
            from src.agents.sentiment.pipeline import analyze_text, analyze_and_save

            lines_out = []
            news_items = [t.strip() for t in text.strip().splitlines() if t.strip()]
            label_cn_map = {"positive": "正面", "negative": "负面", "neutral": "中性"}

            if not save:
                # ── 不入库：直接调 analyze_text ──
                for item_text in news_items:
                    result = analyze_text(item_text)
                    label_cn = label_cn_map.get(result["label"], result["label"])
                    line = (
                        f"【{label_cn}({result['value']:+.2f})】{item_text[:60]}\n"
                        f"  事件类型：{result.get('event_type') or '未识别'}\n"
                        f"  抽取实体：{result.get('entities') or '无'}\n"
                    )
                    lines_out.append(line)
            else:
                # ── 入库：写 hot_news + news_sentiment_analysis ──
                from src.db.engine import get_db_session
                from src.db.mappers.sentiment_mapper import SentimentMapper
                from src.db.models.market import HotNews, NewsSentimentAnalysis, NewsSentimentSector

                with get_db_session() as session:
                    mapper = SentimentMapper()
                    for item_text in news_items:
                        news = HotNews(source="agent_query", title=item_text[:500])
                        session.add(news)
                        session.flush()
                        analyze_and_save(news.id, news.title, None, session)

                        result: NewsSentimentAnalysis = mapper.get_by_news_id(session, news.id)
                        if not result:
                            lines_out.append(f"【分析失败】{item_text[:60]}")
                            continue

                        label_cn = label_cn_map.get(result.sentiment_label, result.sentiment_label)
                        line = (
                            f"【{label_cn}({float(result.sentiment_value):+.2f})】{item_text[:60]}\n"
                            f"  事件类型：{result.event_type or '未识别'}\n"
                            f"  抽取实体：{result.event_entities or '无'}\n"
                            f"  影响等级：{'★' * (result.impact_level or 1)}\n"
                        )
                        sector_rows = (
                            session.query(NewsSentimentSector)
                            .filter_by(sentiment_id=result.id)
                            .all()
                        )
                        if sector_rows:
                            sector_parts = []
                            for s in sector_rows:
                                factor = mapper.get_sector_sentiment_factor(
                                    session, s.sector_num, days=sector_days
                                )
                                factor_str = f"{factor:+.3f}" if factor is not None else "暂无数据"
                                sector_parts.append(f"{s.sector_name}（近{sector_days}日情感因子：{factor_str}）")
                            line += f"  关联板块：{'、'.join(sector_parts)}\n"
                        else:
                            line += "  关联板块：未匹配\n"
                        lines_out.append(line)

            return "\n".join(lines_out) if lines_out else "未提取到有效新闻内容。"

        except ImportError:
            return "FinBERT 未安装，请先执行：pip install transformers torch"
        except Exception as e:
            logger.error(f"analyze_news_impact 失败: {e}")
            return f"分析失败: {e}"

    _ALLOWED_TABLES = {
        "technical_indicators", "analysis_results",
        "sectors", "stock_sector_mapping", "monitored_stocks",
        "hot_news", "news_sentiment_analysis",
        "blog_posts", "blog_bullish_stocks", "ai_daily_picks",
    }

    def execute_sql(sql: str) -> str:
        """执行只读 SELECT 查询，仅限白名单表，返回格式化结果。"""
        sql_stripped = sql.strip().rstrip(";").strip()

        # 只允许 SELECT
        if not sql_stripped.upper().startswith("SELECT"):
            return "只允许 SELECT 查询，禁止写操作。"

        # 检查是否包含非白名单表（简单正则匹配 FROM/JOIN 后的表名）
        import re
        referenced = set(re.findall(r'(?:FROM|JOIN)\s+([a-zA-Z_]+)', sql_stripped, re.IGNORECASE))
        blocked = referenced - _ALLOWED_TABLES
        if blocked:
            return f"查询包含不允许访问的表：{', '.join(blocked)}。仅允许查询：{', '.join(sorted(_ALLOWED_TABLES))}"

        try:
            from src.db.engine import get_db_session
            from sqlalchemy import text
            with get_db_session() as session:
                result = session.execute(text(sql_stripped))
                rows = result.fetchmany(100)
                if not rows:
                    return "查询结果为空。"
                cols = list(result.keys())
                lines = [" | ".join(cols)]
                lines.append("-" * max(len(lines[0]), 20))
                for row in rows:
                    lines.append(" | ".join("NULL" if v is None else str(v) for v in row))
                if len(rows) == 100:
                    lines.append("（结果已截断，最多显示100行）")
                return "\n".join(lines)
        except Exception as e:
            logger.error(f"execute_sql 失败: {e}")
            return f"SQL 执行失败: {e}"

    def get_ai_daily_picks(days: int = 3) -> str:
        """查询最近 N 天 AI 每日荐股记录，含推荐理由和数据来源。"""
        try:
            from src.db.engine import get_db_session
            from src.db.mappers.daily_pick_mapper import DailyPickMapper

            mapper = DailyPickMapper()
            with get_db_session() as session:
                picks = mapper.get_recent(session, days=days)

            if not picks:
                return f"最近 {days} 天暂无 AI 荐股记录。"

            lines = [f"最近 {days} 天 AI 荐股（共 {len(picks)} 条）：\n"]
            for p in picks:
                lines.append(
                    f"[{p.pick_date}] {p.stock_name}（{p.stock_code}）\n"
                    f"  推荐理由：{p.reason}\n"
                    f"  数据来源：{p.sources or '—'}"
                )
            return "\n\n".join(lines)
        except Exception as e:
            logger.error("get_ai_daily_picks 失败: %s", e)
            return f"查询失败: {e}"

    def get_stock_price_history(stock_code: str, days: int = 10) -> str:
        """查询指定股票最近 N 个交易日的价格数据（开/高/低/收/成交量）。"""
        try:
            from src.db.engine import get_db_session
            from src.db.models.stock import TechnicalIndicator

            with get_db_session() as session:
                rows = (
                    session.query(
                        TechnicalIndicator.calc_date,
                        TechnicalIndicator.open,
                        TechnicalIndicator.high,
                        TechnicalIndicator.low,
                        TechnicalIndicator.close,
                        TechnicalIndicator.volume,
                    )
                    .filter(TechnicalIndicator.stock_code == stock_code)
                    .order_by(TechnicalIndicator.calc_date.desc())
                    .limit(days)
                    .all()
                )

            if not rows:
                return f"未找到 {stock_code} 的价格数据。"

            rows = list(reversed(rows))
            lines = [f"{'日期':<12}{'开盘':>8}{'最高':>8}{'最低':>8}{'收盘':>8}{'成交量':>14}"]
            lines.append("-" * 60)
            for r in rows:
                lines.append(
                    f"{str(r.calc_date):<12}"
                    f"{float(r.open or 0):>8.2f}"
                    f"{float(r.high or 0):>8.2f}"
                    f"{float(r.low or 0):>8.2f}"
                    f"{float(r.close or 0):>8.2f}"
                    f"{int(r.volume or 0):>14,}"
                )
            return "\n".join(lines)

        except Exception as e:
            logger.error(f"get_stock_price_history 失败: {e}")
            return f"查询失败: {e}"

    return [
        StructuredTool.from_function(
            func=get_stock_analysis,
            name="get_stock_analysis",
            description=(
                "查询某只股票的最新量化分析结论，包含技术评分、买卖信号、仓位建议、风险等级及核心技术指标。"
                "适合问「000001 现在能买吗」「贵州茅台的技术面怎么样」「这只股票评分多少」。"
                "只需要单只股票的综合结论时优先用此工具，无需调 execute_sql。"
            ),
            args_schema=StockCodeInput,
        ),
        StructuredTool.from_function(
            func=get_sector_stocks,
            name="get_sector_stocks",
            description=(
                "查询某个板块下所有个股的最新量化分析表现，判断板块整体强弱与内部分化。"
                "适合问「人工智能板块哪些股票评分高」「新能源板块整体怎么样」。"
                "需要看板块内个股排名时用此工具，无需调 execute_sql。"
            ),
            args_schema=SectorNameInput,
        ),
        StructuredTool.from_function(
            func=get_blog_insights,
            name="get_blog_insights",
            description=(
                "获取财经博主的 AI 分析摘要与观点，可按博主名筛选。"
                "适合问「最近博主都在说什么」「老K对新能源怎么看」「有没有博主提到比亚迪」。"
                "查看博主观点时优先用此工具，无需调 execute_sql。"
            ),
            args_schema=BlogInsightsInput,
        ),
        StructuredTool.from_function(
            func=get_stock_indicators_history,
            name="get_stock_indicators_history",
            description=(
                "查询某只股票最近 N 天的技术指标历史序列，包含 MA5/10/20/60、RSI、MACD、布林带、ATR。"
                "适合问「000001 最近60天的 RSI 走势」「MACD 有没有金叉」「布林带是否收窄」。"
                "需要历史指标趋势分析时用此工具；若只需要最新一条数据，用 get_stock_analysis 即可。"
            ),
            args_schema=StockIndicatorsInput,
        ),
        StructuredTool.from_function(
            func=search_financial_news,
            name="search_financial_news",
            description=(
                "联网实时搜索金融资讯，获取数据库中没有的最新信息。"
                "适合问「今天有什么重大财经新闻」「某公司最新公告」「行业最新政策」。"
                "查询实时/今日/最新信息时优先用此工具；若查历史新闻数据用 execute_sql 查 hot_news 表。"
            ),
            args_schema=SearchQueryInput,
        ),
        StructuredTool.from_function(
            func=query_stocks_by_signal,
            name="query_stocks_by_signal",
            description=(
                "按买卖信号筛选个股，每只股票取最新一条，按技术评分降序返回。"
                "signal 可选：STRONG_BUY / BUY / HOLD / SELL / STRONG_SELL。"
                "适合问「现在有哪些强烈买入信号的股票」「有哪些股票发出卖出信号」。"
                "按信号批量筛选时用此工具，比 execute_sql 更快。"
            ),
            args_schema=SignalQueryInput,
        ),
        StructuredTool.from_function(
            func=get_stocks_by_concepts,
            name="get_stocks_by_concepts",
            description=(
                "根据模糊概念关键词语义匹配板块，返回每个板块成交量最高的前3只股票。"
                "适合问「芯片概念有哪些股票」「AI算力相关的标的」「新能源汽车板块龙头」。"
                "输入自然语言概念词时用此工具；若已知精确板块名称用 get_sector_stocks。"
            ),
            args_schema=ConceptsInput,
        ),
        StructuredTool.from_function(
            func=get_stock_price_history,
            name="get_stock_price_history",
            description=(
                "查询某只股票最近 N 个交易日的 K 线价格数据（开/高/低/收/成交量）。"
                "适合问「000001 最近10天股价」「上周收盘价是多少」「近期价格波动范围」。"
                "只需要价格数据时用此工具；若同时需要技术指标用 get_stock_indicators_history。"
            ),
            args_schema=StockPriceInput,
        ),
        StructuredTool.from_function(
            func=analyze_news_impact,
            name="analyze_news_impact",
            description=(
                "对输入的新闻文本做 FinBERT 情感打分（正面/负面/中性，量化值-1~+1）并抽取关联板块。"
                "适合问「这条新闻对市场有什么影响」「煤矿事故会影响哪些板块」「帮我分析这段文字的情感」。"
                "分析用户粘贴进来的新闻文本时用此工具；查询数据库已有新闻情感数据用 execute_sql。"
            ),
            args_schema=NewsImpactInput,
        ),
        StructuredTool.from_function(
            func=get_ai_daily_picks,
            name="get_ai_daily_picks",
            description=(
                "查询最近 N 天的 AI 每日荐股记录，包含推荐股票代码、名称、推荐理由和数据来源。"
                "适合问「AI 今天推荐了哪些股票」「最近几天荐股有哪些」「有没有新的 AI 选股」。"
                "需要了解系统自动选股结果时优先用此工具，无需调 execute_sql。"
            ),
            args_schema=DailyPickInput,
        ),
        StructuredTool.from_function(
            func=execute_sql,
            name="execute_sql",
            description=(
                "执行自定义 SQL SELECT 查询，灵活获取数据库中的任意数据。"
                "适合问「统计各信号的股票数量」「查询某日期之后的新闻情感均值」「联查板块和分析结果」等复杂需求。"
                "当上述专用工具都无法满足时才使用此工具，避免对简单查询使用 SQL。"
                "仅限 SELECT，可查表：technical_indicators / analysis_results / sectors / stock_sector_mapping / "
                "monitored_stocks / hot_news / news_sentiment_analysis / blog_posts / blog_bullish_stocks / ai_daily_picks。"
            ),
            args_schema=SqlQueryInput,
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
