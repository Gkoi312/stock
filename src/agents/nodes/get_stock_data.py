from ..schemas import AgentState
from ..schemas import Agent_Stock_State
from ...database import MySQLDatabase
import logging
import json
from ..agent_config import llm

logger = logging.getLogger(__name__)

def stock_data_node(state: AgentState):
    """
    [数据 Agent] 整合实时数据与本地数据库历史分析
    """
    MYSQL_CONFIG = {
    'pool_size': 10,
    'host': 'localhost',
    'user': 'guofeng',
    'password': 'gfadm123.',
    'database': 'lianghua',
    'port': 3306,
    }
    config = {
        'mysql_config': MYSQL_CONFIG
    }
    db = MySQLDatabase(config['mysql_config'])
    #codes = state.get("target_codes", [])
    #if not codes:
    #    return {"stock_data": []}

    # 1. 获取全量可用的股票代码
    logger.info(f"📈 正在获取股票的实时行情...")
    all_stock_codes = db.get_all_sectors_with_stocks()
    selectors= db.get_all_sectors()
    


    #llm分析
    prompt_data = f"""
    请你作为一名资深的股票分析师，基于主题{state.get("hot_topics", [])},{state.get("bad_topics", [])}，
    以及可用的板块代码和板块名称以及股票代码：{selectors}
    提取出多个与上述主题强关联的股票代码（6位数字）。
    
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
    
    history_records = db.get_analysis_with_sectors_by_code_list(codes)





    return {"stock_data": history_records}



def get_stock_detail_data(state:Agent_Stock_State):
    """
    [数据 Agent] 整合实时数据与本地数据库历史分析
    """

    MYSQL_CONFIG = {
    'pool_size': 10,
    'host': 'localhost',
    'user': 'guofeng',
    'password': 'gfadm123.',
    'database': 'lianghua',
    'port': 3306,
    }
    config = {
        'mysql_config': MYSQL_CONFIG
    }
    db = MySQLDatabase(config['mysql_config'])
    stock_code = state.get("stock_code",[])
    target_code= db.get_sectors_by_stock(stock_code)
    history_records= db.get_stock_indicators_history_list(stock_code,30)#todo
    recent_result = db.get_recent_analysis(stock_code,1)

    return {"stock_data":recent_result,"history_records":history_records ,"target_code":target_code }