from ..schemas import AgentState
from ..config import llm, search_tool

def news_collector_node(state: AgentState):
    """
    [信息搜集 Agent] 获取市场热点
    """
    print("\n🔍 [1/4] 正在搜集市场热点...")
    
    # 1. 搜索
    query = "摩根大通 J.P. Morgan Chase, 高盛 Goldman Sachs, 美林 Merrill Lynch, 摩根士丹利 Morgan Stanley, 花旗集团 Citigroup 关于中国股市,期货市场,美股市场的最新宏观经济分析和市场研究报告"
    try:
        search_results = search_tool.invoke(query)
    except Exception:
        search_results = "搜索超时"
    #以及揭示当前市场可能存在的风险的题材和板块。
    # 2. 总结
    prompt_good_topic = f"""
    根据以下搜索结果，提取 5 个最热门的投资题材或概念板块。
    返回返回题材名称，用逗号分隔，不要包含其他文字。
    搜索结果: {search_results}
    """
    prompt_bad_topic =f"""
    根据以下搜索结果，揭示当前市场可能存在的风险的题材和板块。
    返回返回题材名称，用逗号分隔，不要包含其他文字。
    搜索结果: {search_results}
    """
    response_good = llm.invoke(prompt_good_topic)
    response_bad = llm.invoke(prompt_bad_topic)
    topics_good = [t.strip() for t in response_good.content.split(",")]
    topics_bad =[t.strip() for t in response_bad.content.split(",")]
    print(f"   -> 捕捉热点: {topics_good},{topics_bad}")
    return {"hot_topics": topics_good,"bad_topics":topics_bad}