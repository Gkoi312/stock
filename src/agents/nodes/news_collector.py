from ..schemas import AgentState
from ..agent_config import llm, search_tool
import json
import logging

logger = logging.getLogger(__name__)
def news_collector_node(state: AgentState):
    """
    [信息搜集 Agent] 获取市场热点
    """
    logger.info("\n🔍 [1/4] 正在搜集市场热点...")
    
    # 1. 搜索
    query = "摩根大通 J.P. Morgan Chase, 高盛 Goldman Sachs, 美林 Merrill Lynch, 摩根士丹利 Morgan Stanley, 花旗集团 Citigroup 关于中国股市,期货市场,美股市场的最新宏观经济分析和市场研究报告"
    try:
        search_results = search_tool.invoke(query)
    except Exception:
        search_results = "搜索超时"
    #以及揭示当前市场可能存在的风险的题材和板块。
    # 2. 总结 (合并为一个 Prompt)
    logger.info(f"\n📝 正在分析搜索结果，提取热门机会和风险预警...{search_results}")
    prompt_combined = f"""
    根据以下搜索结果，请同时提取：
    1. 【热门机会】5 个最热门的投资题材或概念板块。
    2. 【风险预警】当前市场可能存在下跌风险的题材或板块。
    
    请严格仅返回一个合法的 JSON 对象，格式如下：
    {{
        "hot_topics": ["题材A", "题材B", ...],
        "bad_topics": ["风险题材C", "风险题材D", ...]
    }}
    
    注意：不要使用 Markdown 格式(如 ```json),直接返回 JSON 字符串。
    
    搜索结果: {search_results}
    """
    
    # 调用一次 LLM
    response = llm.invoke(prompt_combined)
    
    # 解析数据
    try:
        content = response.content.strip()
        
        # 简单的清洗逻辑，防止模型偶尔还是加了 Markdown 代码块
        if content.startswith("```json"):
            content = content[7:]
        if content.endswith("```"):
            content = content[:-3]
            
        data = json.loads(content)
        
        topics_good = data.get("hot_topics", [])
        topics_bad = data.get("bad_topics", [])
        
    except Exception as e:
        logging.error(f"⚠️ 解析结果失败: {e} | 原始内容: {response.content}")
        # 兜底策略
        topics_good = [] 
        topics_bad = []

    logging.info(f"   -> 捕捉热点: {topics_good}")
    logging.info(f"   -> 风险预警: {topics_bad}")

    return {"hot_topics": topics_good, "bad_topics": topics_bad}