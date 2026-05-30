from ..schemas import AgentState
from ..schemas import Agent_Stock_State
from ..agent_config import llm, search_tool
import json
import logging
import concurrent.futures
from datetime import datetime
from ..agent_config import llm as default_llm
from ..dataflows.news.realtime_news import get_realtime_stock_news
from ..dataflows.news.chinese_finance import get_market_breadth_data
from ..dataflows.news.cls_news import get_cls_news
from ..dataflows.news.sector_flows import get_sector_fund_flows, get_concept_movers
from ..dataflows.news.blog_insights import get_recent_blog_insights

logger = logging.getLogger(__name__)


def news_collector_node(state: AgentState):
    """
    [信息搜集 Agent] 四路并行拉取真实数据，再由 LLM 做交叉验证合成。

    数据源：
      1. get_market_breadth_data()   — 大盘涨跌家数/成交量（已有）
      2. get_sector_fund_flows()     — 行业板块资金流向（AKShare）
      3. get_concept_movers()        — 概念板块今日涨跌（AKShare）
      4. get_cls_news()              — 财联社实时电报
      5. get_recent_blog_insights()  — 本地博主 AI 分析结果

    LLM 角色：合成器，找"新闻 + 资金 + 博主"三方都印证的热点，
              而非凭空生成。
    """
    logger.info("\n🔍 [1/4] 正在搜集市场信息（五路并行）...")

    today = datetime.now().strftime("%Y-%m-%d")
    llm = state.get("llm") or default_llm

    # ── Step 1: 五路并行 IO ─────────────────────────────────────
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        f_market   = executor.submit(get_market_breadth_data)
        f_sector   = executor.submit(get_sector_fund_flows)
        f_concept  = executor.submit(get_concept_movers)
        f_cls      = executor.submit(get_cls_news)
        f_blog     = executor.submit(get_recent_blog_insights)

        market_raw    = f_market.result()
        sector_flows  = f_sector.result()
        concept_moves = f_concept.result()
        cls_news      = f_cls.result()
        blog_insights = f_blog.result()

    logger.info(f"📊 大盘数据:   {len(market_raw)} 字符")
    logger.info(f"💰 板块资金:   {len(sector_flows)} 字符")
    logger.info(f"📐 概念涨跌:   {len(concept_moves)} 字符")
    logger.info(f"📰 财联社:     {len(cls_news)} 字符")
    logger.info(f"✍️  博主分析:  {len(blog_insights)} 字符")

    # ── Step 2: LLM-A  大盘情绪（文字，不需要 JSON）────────────
    if market_raw:
        prompt_sentiment = f"""
你是一名资深A股市场分析师。根据以下实时大盘数据，用2-3句话给出今日大盘情绪判断和短期走势预判。
要求：简洁专业，直接给出结论，不要废话。

{market_raw}

输出格式（纯文字，不要JSON）：
今日大盘情绪：[情绪描述]。[支撑判断的关键数据]。短期走势预判：[预判]。
"""
        try:
            resp = llm.invoke(prompt_sentiment)
            raw = resp.content if hasattr(resp, "content") else str(resp)
            if isinstance(raw, list):
                raw = "".join(b.get("text", "") for b in raw if b.get("type") == "text")
            market_sentiment = raw.strip()
        except Exception as e:
            logger.error(f"大盘情绪 LLM 调用失败: {e}")
            market_sentiment = market_raw
    else:
        market_sentiment = "大盘数据获取失败，无法分析。"

    logger.info(f"📈 大盘情绪: {market_sentiment[:100]}...")

    # ── Step 3: LLM-B  交叉验证合成：热点 / 风险 / 新闻摘要 ────
    def _section(title: str, content: str) -> str:
        return f"【{title}】\n{content}" if content else f"【{title}】（数据暂不可用）"

    prompt_combined = f"""
你是一名资深量化策略师，擅长从多个独立信号中发现"共振"机会。
当前日期：{today}

以下是来自四个独立真实数据源的市场信息：

{_section("财联社实时电报（最新财经新闻）", cls_news)}

{_section("行业板块今日资金流向", sector_flows)}

{_section("概念板块今日涨跌幅", concept_moves)}

{_section("追踪博主最新分析观点", blog_insights)}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
分析任务（必须基于以上真实数据，禁止凭空编造）：

1. 【热门题材】：找出 5 个同时满足以下条件之一的板块：
   - 财联社有相关重大新闻 且 该板块资金净流入
   - 概念板块涨幅靠前 且 博主有提及相关标的
   例：财联社报道"碳酸锂报价上涨" + 锂电板块资金净流入 → 输出"锂电/碳酸锂"并注明依据

2. 【风险预警】：找出 5 个负面信号板块：
   - 政策利空新闻 且 资金净流出
   - 或 概念板块跌幅靠前 且 博主有风险提示

3. 【核心新闻】：从财联社电报中提炼 3-5 条最重要的市场新闻（保留时间标签）

约束：
- 每个热点/风险必须注明"依据"（来自哪个数据源的哪条信息）
- 严格输出合法 JSON，禁止 Markdown 代码块

输出格式：
{{
    "hot_topics": ["锂电/碳酸锂（依据：财联社+资金流入）", ...],
    "bad_topics": ["商业地产（依据：政策收紧新闻+资金流出）", ...],
    "news": ["[08:30] 财联社：碳酸锂主力合约上涨3.2%", ...]
}}
"""
    try:
        response = llm.invoke(prompt_combined)
        logging.info(f"LLM-B 返回结果：{response}")
        topics_good, topics_bad, news = parse_gemini_response(response)
    except Exception as e:
        logging.error(f"⚠️ LLM-B 解析结果失败: {e}")
        topics_good, topics_bad, news = [], [], []

    logging.info(f"   -> 热门题材: {topics_good}")
    logging.info(f"   -> 风险预警: {topics_bad}")
    logging.info(f"   -> 核心新闻: {news}")

    return {
        "hot_topics":         topics_good,
        "bad_topics":         topics_bad,
        "news":               news,
        "market_sentiment":   market_sentiment,
        "international_news": cls_news,   # 用财联社替代 google news 作为 intl_raw
    }

def _score_news_lines(raw_text: str) -> list[dict]:
    """
    将原始新闻文本按行拆分，用 FinBERT 对每条打情感分，返回带分数的列表。
    格式：[{"title": "...", "label": "negative", "value": -0.92}, ...]
    """
    try:
        from src.agents.sentiment.pipeline import _run_sentiment
        lines = [l.strip() for l in raw_text.splitlines() if len(l.strip()) > 10][:20]
        scored = []
        for line in lines:
            try:
                s = _run_sentiment(line)
                scored.append({"title": line, "label": s["label"], "value": s["value"]})
            except Exception:
                scored.append({"title": line, "label": "neutral", "value": 0.0})
        return sorted(scored, key=lambda x: abs(x["value"]), reverse=True)
    except Exception as e:
        logger.warning(f"FinBERT 打分失败，跳过: {e}")
        return []


def news_collector_node_stock(state: Agent_Stock_State):
    """
    针对个股的 AI 分析 - 获取相关新闻并用 FinBERT 量化情感打分
    """
    stock_code = state.get("stock_code")
    target_sector = state.get("target_code", "相关行业")
    curr_date = datetime.now().strftime("%Y-%m-%d")

    logger.info(f"🔍 正在搜集股票 {stock_code} 及其行业 ({target_sector}) 的最新资讯...")

    # Step 1: 拉取实时新闻（优先 MCP get_news_data → 降级 realtime_news）
    realtime_news_text = ""
    try:
        from src.infrastructure.mcp.client import get_mcp_tools
        mcp_tools = {t.name: t for t in get_mcp_tools()}
        tool = mcp_tools.get("get_news_data")
        if tool:
            import json as _json, pandas as _pd
            result = tool.invoke({"symbol": stock_code, "recent_n": 20})
            if isinstance(result, str):
                rows = _json.loads(result)
            elif isinstance(result, list):
                rows = result
            else:
                rows = result
            if rows:
                lines = []
                for r in (rows if isinstance(rows, list) else []):
                    title = r.get("title") or r.get("新闻标题") or str(r)
                    time_ = r.get("publish_time") or r.get("发布时间") or ""
                    lines.append(f"[{str(time_)[:16]}] {title}")
                realtime_news_text = "\n".join(lines)
                logger.info(f"✅ MCP get_news_data 获取成功，共 {len(lines)} 条")
    except Exception as e:
        logger.warning(f"⚠️ MCP 新闻获取失败，降级: {e}")

    if not realtime_news_text:
        try:
            realtime_news_text = get_realtime_stock_news(stock_code, curr_date, hours_back=24)
            logger.info(f"✅ 实时新闻获取成功，长度: {len(realtime_news_text)}")
        except Exception as e:
            logger.warning(f"⚠️ 实时新闻获取失败: {e}")

    # Step 2: FinBERT 对每条新闻量化打分，按影响力排序
    scored_news = []
    if realtime_news_text:
        scored_news = _score_news_lines(realtime_news_text)
        logger.info(f"📊 FinBERT 打分完成，共 {len(scored_news)} 条")

    # Step 3: 取情感绝对值最高的 3 条，构建新闻上下文给 LLM 总结
    top3 = scored_news[:3] if scored_news else []
    if top3:
        news_ctx = "\n".join(
            f"[{n['label']}({n['value']:+.2f})] {n['title']}"
            for n in top3
        )
        logger.info(f"📌 情感绝对值 Top3: {[round(n['value'], 2) for n in top3]}")
    else:
        news_ctx = realtime_news_text or "（实时新闻获取失败，请基于已有知识分析）"

    prompt_combined = f"""
    你是一名资深的金融新闻调查员。请针对股票代码为 '{stock_code}'、行业 '{target_sector}' 执行以下分析：

    【实时新闻（已按 FinBERT 情感绝对值筛选出影响力最强的 3 条，正数利好/负数利空）】：
    {news_ctx}

    任务：结合情感分值，分别说明这 3 条新闻对该股价格的影响方向和力度。

    输出要求：
    - 语言简洁专业，总字数控制在 400 字以内。
    - 必须严格返回一个合法的 JSON 对象，不含 Markdown 标记。

    JSON 格式：
    {{
        "news": "此处填入总结后的新闻文本材料"
    }}
    """

    try:
        llm = state.get("llm") or default_llm
        response = llm.invoke(prompt_combined)

        if isinstance(response.content, list):
            content = "".join([b['text'] for b in response.content if b.get('type') == 'text'])
        else:
            content = response.content

        content = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(content)
        news_content = data.get("news", "未搜集到相关有效新闻。")

        logger.info(f"✅ 成功获取个股新闻摘要 (长度: {len(news_content)})")
        return {"news": news_content}

    except Exception as e:
        logger.error(f"❌ 个股新闻搜集或解析失败: {e}")
        return {"news": "新闻搜集服务暂时不可用。"}

def parse_gemini_response(response):
    try:
        # 1. 处理这种 [{'type': 'text', 'text': '...'}] 的结构
        if isinstance(response.content, list):
            # 找到类型为 text 的块并提取内容
            raw_text = "".join([block['text'] for block in response.content if block.get('type') == 'text'])
        else:
            raw_text = response.content

        # 2. 清洗多余的 Markdown 标记
        clean_text = raw_text.strip()
        if clean_text.startswith("```json"):
            clean_text = clean_text[7:]
        if clean_text.endswith("```"):
            clean_text = clean_text[:-3]
        
        # 3. 最终解析
        data = json.loads(clean_text)
        return data.get("hot_topics", []), data.get("bad_topics", []),data.get("news",[])

    except Exception as e:
        logging.error(f"❌ 解析失败: {e}")
        return [], [],[]
    
