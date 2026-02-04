from ..schemas import AgentState
from ...database import MySQLDatabase
import logging
import json
from ..agent_config import llm

logger = logging.getLogger(__name__)

def stock_data_node(state: AgentState):
    """
    [数据 Agent] 整合实时数据与本地数据库历史分析
    """
    codes = state.get("target_codes", [])
    if not codes:
        return {"stock_data": []}

    # 1. 获取全量可用的股票代码
    logger.info(f"📈 正在获取 {len(codes)} 只股票的实时行情...")
    all_stock_codes = MySQLDatabase.get_all_sectors_with_stocks()



    #llm分析
    prompt_data = f"""
    请你作为一名资深的股票分析师，基于主题{state.get("hot_topics", [])},{state.get("bad_topics", [])}，
    以及可用的板块和股票代码：{all_stock_codes}
    提取出多个与上述主题强关联的 A 股股票代码（6位数字）。
    
    要求：
    - 严格返回 JSON 数组格式，例如: ["600519", "000001"]
    - 不要包含任何解释文字或 Markdown 标记。"""
    try:
        response = llm.invoke(prompt_data)
        content = response.content.strip()
        
        # 清洗可能存在的 Markdown 标记
        if content.startswith("```"):
            content = content.splitlines()[1:-1]
            content = "".join(content)
        
        codes = json.loads(content)
        logger.info(f"✅ LLM 提取到的目标代码: {codes}")
        
    except Exception as e:
        logger.error(f"❌ 股票代码解析失败: {e}")
        codes = []

    # 2. 从本地 MySQL 获取历史分析数据
    logger.info("🗄️ 正在检索本地数据库历史记录...")
    history_records = MySQLDatabase.get_analysis_by_code_list(codes)





    return {"stock_data": history_records}