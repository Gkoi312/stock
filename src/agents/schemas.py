from typing import TypedDict, List, Dict

class AgentState(TypedDict):
    """
    全来 Agent 的全局状态定义
    """
    task: str                       # 用户输入的初始任务
    hot_topics: List[str]           # 搜集到的【机会】热点主题 (Good)
    bad_topics: List[str]           # 搜集到的【风险】预警主题 (Bad)
    target_codes: List[str]         # 映射出的股票代码
    stock_data: List[Dict]          # 获取到的详细量价数据
    final_report: str