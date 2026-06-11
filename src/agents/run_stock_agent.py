# /Users/zhangtengda/quanlai/src/agents/run_stock_agent.py
import sys
import os
from typing import Any, Dict
import json
import re
# 确保项目根目录在导入路径中
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from src.agents.graph import create_agent_by_stock_code_graph
from src.agents.agent_config import get_llm_by_provider


def _coerce_text(value) -> str:
    """将 LLM 返回值统一转为字符串（兼容 Gemini 等 list 格式 content）"""
    if value is None:
        return ""
    if isinstance(value, list):
        parts = []
        for block in value:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return str(value)


def _normalize_debate_history(history) -> list:
    """规范化辩论历史，供评测与 API 消费"""
    normalized = []
    for record in history or []:
        if not isinstance(record, dict):
            continue
        normalized.append({
            "round": record.get("round"),
            "bull": _coerce_text(record.get("bull")),
            "bear": _coerce_text(record.get("bear")),
            "key_dispute": _coerce_text(record.get("key_dispute")),
            "summary": _coerce_text(record.get("summary")),
        })
    return normalized


def _build_analysis_context(final_state: Dict) -> Dict:
    """提取分析中间产物，供评测框架与 API 使用"""
    return {
        "news_summary": _coerce_text(final_state.get("news", "")),
        "technical_view": _coerce_text(final_state.get("technical_view", "")),
        "judge_report": _coerce_text(final_state.get("judge_report", "")),
        "debate_history": _normalize_debate_history(final_state.get("debate_history", [])),
    }

def main():
    """
    个股智能分析入口
    """
    # 1. 编译图
    app = create_agent_by_stock_code_graph()

    # 2. 从命令行接收股票代码，默认为 000063
    stock_code = sys.argv[1] if len(sys.argv) > 1 else "600089"

    # 3. 初始化符合 Agent_Stock_State 的状态
    inputs = {
        "stock_code": stock_code,
        "target_code": "",
        "stock_data": [],
        "history_records": [],
        "news": ""
    }

    print(f"\n[AI个股分析系统] 目标代码: {stock_code}")
    print("-" * 40)

    # 4. 运行并获取最终状态
    try:
        # 直接 invoke 获取最终状态
        final_state = app.invoke(inputs)

        # 5. 格式化输出关键结果
        print("\n[分析完成]")
        print(f"行业/板块: {final_state.get('target_code', '未知')}")
        
        if final_state.get('news'):
            print(f"\n[新闻概览]:\n{final_state['news'][:300]}...")
        
        print(f"历史: {final_state.get('history_records', '未知')}")
        print(f"指标: {final_state.get('stock_data', '未知')}")
        # 这里您可以根据 analyst_node 的具体输出逻辑打印分析结论
        final_state.get('analysis_result')
        
    except Exception as e:
        print(f"\n[运行时发生错误]: {e}")

async def run_agent_logic(stock_code: str, emit_callback=None, model: str = None):
    """核心分析逻辑，供 CLI 和 API 共用"""
    app = create_agent_by_stock_code_graph()
    llm_instance = get_llm_by_provider(model) if model else None
    inputs = {
        "stock_code": stock_code,
        "stock_name": "",
        "target_code": "",
        "stock_data": [],
        "history_records": [],
        "news": "",
        "final_report": "",
        "llm": llm_instance,
        # 多轮辩论初始化
        "debate_round": 1,
        "max_rounds": 3,
        "debate_history": [],
        "debate_continue": False,
        "debate_confidence": 0.0,
    }

    # 运行图并获取最终状态
    final_state = inputs
    if emit_callback:
        try:
            for output in app.stream(inputs):
                for key, value in output.items():
                    if not isinstance(value, dict):
                        continue
                    # 从当前累积 state 中取轮次（judge 节点执行后已 +1，所以减 1 得当前轮）
                    current_round = final_state.get("debate_round", 1)

                    if key == "news_collector":
                        emit_callback('ai_status', {'msg': '正在分析新闻热点'})
                        emit_callback('ai_chunk', {'text': '【新闻热点】\n' + str(value.get('news', '')) + '\n\n'})
                    elif key == "bull_analyst_node":
                        emit_callback('ai_status', {'msg': f'第{current_round}轮：正在分析上涨动力'})
                        emit_callback('ai_chunk', {'text': f'【第{current_round}轮 多头观点】\n' + str(value.get('bull_view', '')) + '\n\n'})
                    elif key == "bear_analyst_node":
                        emit_callback('ai_status', {'msg': f'第{current_round}轮：正在分析下跌风险'})
                        emit_callback('ai_chunk', {'text': f'【第{current_round}轮 空头观点】\n' + str(value.get('bear_view', '')) + '\n\n'})
                    elif key == "judge_analyst_node":
                        will_continue = value.get("debate_continue", False)
                        next_round = value.get("debate_round", current_round + 1)
                        if will_continue:
                            emit_callback('ai_status', {'msg': f'第{current_round}轮裁判：分歧较大，进入第{next_round}轮辩论'})
                            emit_callback('ai_chunk', {'text': f'【第{current_round}轮 裁判点评】\n' + str(value.get('judge_report', '')) + '\n\n'})
                        else:
                            emit_callback('ai_status', {'msg': f'第{current_round}轮裁判：已给出终裁'})
                            emit_callback('ai_chunk', {'text': f'【终裁（第{current_round}轮）】\n' + str(value.get('judge_report', '')) + '\n\n'})
                    elif key == "technical_analyst_node":
                        emit_callback('ai_status', {'msg': '正在进行技术面分析'})
                        emit_callback('ai_chunk', {'text': '【技术面分析】\n' + str(value.get('technical_view', '')) + '\n\n'})
                    final_state.update(value)
        except Exception as e:
            emit_callback('ai_error', {'code': 500, 'msg': str(e)})
            raise e
    else:
        final_state = app.invoke(inputs)

    print(f"jjjjj:\n {final_state.get('final_report')}")
    report_json = clean_and_parse_llm_json(final_state.get("final_report"))
    print(f"jjj2jjj:\n{report_json}")

    # 提取分析过程中的中间内容，供调用方保存详情
    analysis_context = _build_analysis_context(final_state)

    if emit_callback and report_json:
        emit_callback('ai_finish', {'result': report_json})

    return report_json, analysis_context

def clean_and_parse_llm_json(raw_text):
    """
    清洗大模型返回的带有 Markdown 标记的 JSON 字符串，并将其解析为 Python 字典。
    """
    if not raw_text:
        return None

    # 1. 尝试使用正则表达式匹配 ```json 和 ``` 之间的内容
    match = re.search(r'```(?:json)?(.*?)```', raw_text, re.DOTALL | re.IGNORECASE)
    
    if match:
        json_str = match.group(1).strip()
    else:
        # 2. 如果没有 Markdown 标记，尝试直接截取第一个 '{' 和最后一个 '}' 之间的内容
        start_idx = raw_text.find('{')
        end_idx = raw_text.rfind('}')
        
        if start_idx != -1 and end_idx != -1:
            json_str = raw_text[start_idx:end_idx+1]
        else:
            # 3. 如果都没有，假设它本身就是一个干净的 JSON 字符串
            json_str = raw_text.strip()

    # 4. 解析为 Python 字典
    try:
        parsed_data = json.loads(json_str)
        return parsed_data
    except json.JSONDecodeError as e:
        print(f"JSON 解析失败: {e}\n原始提取的字符串: {json_str}")
        return None

if __name__ == "__main__":
    main()
