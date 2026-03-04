from ..schemas import AgentState
from ..schemas import Agent_Stock_State
from ..agent_config import llm
import logging
import json
logger = logging.getLogger(__name__)

def analyst_node(state: AgentState):
    """
    [分析 Agent] 生成结构化报告
    """
    logging.info("\n💡 [4/4] 正在生成格式化投资分析报告...")
    
    topics = state.get("hot_topics", [])
    risks = state.get("bad_topics", [])
    stock_data = state.get("stock_data", [])
    news = state.get("news",[])
    
    if not stock_data:
        return {"final_report": "⚠️ 由于数据获取失败，无法生成详细分析报告。"}

    # 1. 构造强约束的 Prompt
    prompt = f"""
    你是一名顶级基金经理。请结合市场热点和情绪，股票交易数据和技术指标，并结合以下数据生成一份结构化的投资报告。
    【热点新闻】: {news}
    【市场机会】: {topics}
    【风险预警】: {risks}
    【个股数据】: {stock_data}
    
    要求严格按以下 JSON 格式返回，不要包含任何其他说明文字或 Markdown 标签：
    {{
        "market_analysis": "这里是针对近期新闻热点的分析建议，控制在300字以内，逻辑清晰。",
        "stock_details": [
            {{
                "name": "股票名称",
                "code": "股票代码",
                "price": "当前价格",
                "recommendation": "买入/观望/卖出",
                "tp": "止盈点价格 (仅买入时提供，否则为null)",
                "sl": "止损点价格 (仅买入时提供，否则为null)",
                "reason": "简短建议理由"
            }}
        ]
    }}
    """
    
    try:
        # 2. 调用模型并解析 JSON
        response = llm.invoke(prompt)
        logging.info(f"f:llm返回信息: {response}")
        content = response.content.strip()
        
        # 清洗可能存在的 Markdown 格式
        if content.startswith("```json"): content = content[7:]
        if content.endswith("```"): content = content[:-3]
        
        report_data = json.loads(content)
        
        # 3. 组装 Markdown 格式的最终报告（给人看的）
        final_markdown = f"## 📈 市场分析建议\n\n{report_data['market_analysis']}\n\n"
        final_markdown += "## 🔍 个股分析详情\n\n"
        final_markdown += "| 股票名称 | 代码 | 现价 | 建议 | 止盈/止损 | 理由 |\n"
        final_markdown += "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
        
        for s in report_data['stock_details']:
            tp_sl = f"{s['tp']} / {s['sl']}" if s['recommendation'] == "买入" else "--"
            final_markdown += f"| {s['name']} | {s['code']} | {s['price']} | **{s['recommendation']}** | {tp_sl} | {s['reason']} |\n"

        # 4. 返回结果
        # 同时返回字符串报告（展示用）和原始字典（后续存库用）
        return {
            "final_report": final_markdown,
            #"structured_results": report_data['stock_details']
        }

    except Exception as e:
        logger.error(f"❌ 报告生成或解析失败: {e}")
        return {"final_report": "⚠️ 报告格式化解析失败，请检查模型输出内容。"}
    
def analyst_node(state: Agent_Stock_State):
    """
    [分析 Agent] 生成结构化报告
    """
    logging.info("\n💡 [4/4] 正在生成格式化投资分析报告...")
    
    target_code = state.get("target_code", [])
    stock_data = state.get("stock_data", [])
    news = state.get("news",[])
    history_records = state.get("history_records",[])
    judge_report = state.get("judge_report",[])
    if not stock_data:
        return {"final_report": "⚠️ 由于数据获取失败，无法生成详细分析报告。"}

    # 1. 构造强约束的 Prompt
    prompt = f"""
    你是一名顶级基金经理。请结合市场热点和情绪，以及多空两个观点和裁判的专业判断，判断当前是买入/观望/卖出并结合以下数据生成一份结构化的投资报告。
    【热点新闻】: {news}
    【量化指标】: {stock_data}
    【历史数据】: {history_records}
    【多空和裁判判断】:{judge_report}
    要求严格按以下 JSON 格式返回，不要包含任何其他说明文字或 Markdown 标签：
    {{
        "stock_details": [
            {{
                "name": "股票名称",
                "code": "股票代码",
                "price": "当前价格",
                "recommendation": "买入/观望/卖出",
                "tp": "止盈点价格 (仅买入时提供，否则为null)",
                "sl": "止损点价格 (仅买入时提供，否则为null)",
                "reason": "简短建议理由300字"
            }}
        ]
    }}
    """
    
    try:
        # 2. 调用模型并解析 JSON
        response = llm.invoke(prompt)
        logging.info(f"f:llm返回信息: {response}")
        logger.info(f"llm:{response}")
        print(f"llm{response.content}")
        content = response.content.strip()
        
        # 清洗可能存在的 Markdown 格式
        if content.startswith("```json"): content = content[7:]
        if content.endswith("```"): content = content[:-3]
        
        report_data = json.loads(content)
        
        # 3. 组装 Markdown 格式的最终报告（给人看的）
        final_markdown = f"## 📈 市场分析建议\n\n{report_data['market_analysis']}\n\n"
        final_markdown += "## 🔍 个股分析详情\n\n"
        final_markdown += "| 股票名称 | 代码 | 现价 | 建议 | 止盈/止损 | 理由 |\n"
        final_markdown += "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
        
        for s in report_data['stock_details']:
            tp_sl = f"{s['tp']} / {s['sl']}" if s['recommendation'] == "买入" else "--"
            final_markdown += f"| {s['name']} | {s['code']} | {s['price']} | **{s['recommendation']}** | {tp_sl} | {s['reason']} |\n"

        # 4. 返回结果
        # 同时返回字符串报告（展示用）和原始字典（后续存库用）
        return {
            "final_report": final_markdown,
            #"structured_results": report_data['stock_details']
        }

    except Exception as e:
        logger.error(f"❌ 报告或解析失败: {e}")
        return {"final_report": "⚠️ 报告格式化解析失败，请检查模型输出内容。"}



