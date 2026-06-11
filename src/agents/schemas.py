from typing import TypedDict, List, Dict, Any

class AgentState(TypedDict):
    """
    全来 Agent 的全局状态定义
    """
    task: str                       # 用户输入的初始任务
    hot_topics: List[str]           # 搜集到的【机会】热点主题 (Good)
    bad_topics: List[str]           # 搜集到的【风险】预警主题 (Bad)
    news: str                       # 新闻材料（国际宏观新闻摘要）
    market_sentiment: str           # 大盘情绪分析（LLM 基于实时数据的判断）
    international_news: str         # 国际宏观新闻原始文本（供下游节点二次使用）
    target_codes: List[str]         # 映射出的股票代码
    stock_data: List[Dict]          # 获取到的详细量化数据
    final_report: str

class Agent_Stock_State(TypedDict):
    """个股的 AI 深度分析状态"""
    stock_code :str                 # 股票代码
    stock_name :str                 # 股票名称（从数据库/数据中提取，数据缺失时可为空字符串）
    target_code: str                # 股票所属行业板块
    stock_data: List[Dict]          # 获取到的详细量价数据
    history_records: List[Dict]     # 历史数据
    news: str                       # 新闻材料
    bull_view: str                  # 当前轮看多分析观点
    bear_view: str                  # 当前轮看空分析观点
    judge_report: str               # 裁判给出的最终 JSON 结论
    technical_view: str             # 技术面分析结论
    final_report: str
    llm: Any                        # 动态传入的 LLM 实例
    # 多轮辩论控制字段
    debate_round: int               # 当前辩论轮次（从 1 开始）
    max_rounds: int                 # 最大辩论轮数（默认 3）
    debate_history: List[Dict]      # 每轮记录：[{"round":1,"bull":"...","bear":"...","key_dispute":"..."}]
    debate_continue: bool           # judge 决定是否继续辩论
    debate_confidence: float        # judge 当前结论的置信度 0~1
