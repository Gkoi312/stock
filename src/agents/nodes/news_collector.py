from ..schemas import AgentState
from ..schemas import Agent_Stock_State
from ..agent_config import llm, search_tool
import json
import logging
from datetime import datetime
from ..agent_config import llm as default_llm
from ..dataflows.news.realtime_news import get_realtime_stock_news
from tavily import TavilyClient
logger = logging.getLogger(__name__)
def news_collector_node(state: AgentState):
    """
    [信息搜集 Agent] 获取市场热点
    """
    logger.info("\n🔍 [1/4] 正在搜集市场热点...")
    
    # 1. 搜索
    query = "摩根大通 J.P. Morgan Chase, 高盛 Goldman Sachs, 美林 Merrill Lynch, 摩根士丹利 Morgan Stanley, 花旗集团 Citigroup 关于中国股市,期货市场,美股市场的最新宏观经济分析和市场研究报告"
    #try:
        #search_results = search_tool.invoke(query)
    #except Exception:
        #search_results = "搜索超时"
    #以及揭示当前市场可能存在的风险的题材和板块。
    # 2. 总结 (合并为一个 Prompt)
    logger.info(f"\n📝 正在分析搜索结果，提取热门机会和风险预警...")
    today = "2026-03-02"

    prompt_combined = f"""
    角色：你是一名资深全球宏观策略师，擅长从海量资讯中洞察“灰度关联”和趋势拐点。
    当前日期：{today}
    你需要从最近72小时的新闻中提取出可以影响到金融波动的新闻并分析影响，从而总结出5个可能上涨的板块 和5 个潜在的“黑天鹅”或结构性风险板块
    任务目标：
    基于上述搜索线索，结合当前全球宏观环境，进行深度筛选：

    1. 【热门机会】：提取 5 个具备“趋势持续性”的投资题材板块名称。
    2. 【风险预警】：识别 5 个潜在的“黑天鹅”或结构性风险板块。
    3. 【权威新闻】：汇总过去 72 小时内最重大的国际宏观新闻（如降息决策、重磅数据发布）。

    约束条件：
    - 严格输出合法 JSON，禁止包含 Markdown 代码块（```json）。
    - 如果没有查到 2026 年 2 月以后的信息，请在 news 字段提示“数据时效性受限”。

    输出格式：
    {{
        "hot_topics": ["趋势A", "趋势B", ...],
        "bad_topics": ["风险X", "风险Y", ...],
        "news": ["1.新闻条目A; 2.新闻条目B..."]
    }}
"""
    llm = state.get("llm") or default_llm
    # 调用一次 LLM
    response = llm.invoke(prompt_combined)
    
    # 解析数据
    try:
        logging.info(f"已获取到llm返回结果：{response}")
        topics_good,topics_bad ,news= parse_gemini_response(response)
        
    except Exception as e:
        logging.error(f"⚠️ 解析结果失败: {e} | 原始内容: {response.content}")
        # 兜底策略
        topics_good = [] 
        topics_bad = []

    logging.info(f"   -> 捕捉热点: {topics_good}")
    logging.info(f"   -> 风险预警: {topics_bad}")
    logging.info(f"   -> 市场新闻: {news}")
    return {"hot_topics": topics_good, "bad_topics": topics_bad,"news":news}

def news_collector_node_stock(state: Agent_Stock_State):
    """
    针对个股的 AI 分析 - 获取相关新闻与行业背景
    """
    stock_code = state.get("stock_code")
    target_sector = state.get("target_code", "相关行业")
    curr_date = datetime.now().strftime("%Y-%m-%d")

    logger.info(f"🔍 正在搜集股票 {stock_code} 及其行业 ({target_sector}) 的最新资讯...")

    # 1. 调用实时新闻工具获取真实新闻数据
    realtime_news_text = ""
    try:
        logger.info(f"📡 正在调用 get_realtime_stock_news 获取 {stock_code} 实时新闻...")
        realtime_news_text = get_realtime_stock_news(stock_code, curr_date, hours_back=24)
        logger.info(f"✅ 实时新闻获取成功，长度: {len(realtime_news_text)}")
        logger.info(f"{realtime_news_text}")
    except Exception as e:
        logger.warning(f"⚠️ 实时新闻获取失败，将由 LLM 自行推断: {e}")

    prompt_combined = f"""
    你是一名资深的金融新闻调查员。请针对股票代码为 '{stock_code}' 的公司及其所属行业 '{target_sector}' 执行以下分析任务：

    {'【实时新闻原始数据】（请优先基于以下真实新闻进行分析）：' + realtime_news_text if realtime_news_text else '（实时新闻获取失败，请基于已有知识进行分析）'}

    任务要求：

     从金融角度总结当前对该股和行业影响最显著的 3 条核心新闻并给出对股价的变化影响程度（-1，1），1为上涨最大影响，-1是下跌最大影响。

    输出要求：
    - 语言简洁专业，总字数控制在 400 字以内。
    - 必须严格返回一个合法的 JSON 对象。
    - 不要包含 Markdown 标记（如 ```json）。

    JSON 格式示例：
    {{
        "news": "此处填入总结后的新闻文本材料"
    }}
    """

    try:
        # 调用 LLM
        llm = state.get("llm") or default_llm
        logger.info(f"正在调用 LLM 获取个股新闻...LLM: {llm}")
        response = llm.invoke(prompt_combined)
        
        # 处理返回结果（支持列表或字符串内容）
        if isinstance(response.content, list):
            content = "".join([block['text'] for block in response.content if block.get('type') == 'text'])
        else:
            content = response.content
            
        # 清洗 Markdown
        content = content.strip()
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
            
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
    
def getStockFinace(stockcode:str) :
    serchwords = f"""{stockcode}业绩财报"""
    tavilyResponse =serch(serchwords)

    return None
def serch( queryWords:str):
    # To install: pip install tavily-python

    client = TavilyClient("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")
    response = client.search(
        query=queryWords,
        search_depth="advanced",
        max_results=3,
        time_range="week"
    )
    print(response)

    return response