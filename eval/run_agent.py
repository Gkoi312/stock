"""
Agent 适配层 — 评测框架与真实 Agent 之间的接缝

这个文件是你需要根据项目结构调整的唯一「胶水代码」。
它的职责是：
  1. 接收 stock_code + LLM 实例
  2. 调用真实的 run_agent_logic()
  3. 返回 (result_json, analysis_context, trace)

如果 run_agent_logic 的签名变了，只改这个文件即可。
"""

import asyncio
import os
import sys
import time
from typing import Dict, List, Optional, Tuple

# 确保项目根目录在导入路径中
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


def run_agent(
    stock_code: str,
    provider: str = None,
) -> Tuple[Optional[Dict], Dict, List[Dict]]:
    """
    运行个股深度分析 Agent 并返回 (result_json, analysis_context, trace)。

    参数:
        stock_code:  6 位 A 股代码
        provider:    LLM provider 名称（如 'deepseek-v4-pro', 'deepseek', 'gemini', 'doubao'）
                     默认 None，使用 agent 内部的默认 LLM

    返回:
        result_json:       clean_and_parse_llm_json 解析后的 dict，失败时为 None
        analysis_context:  {"news_summary": str, "technical_view": str, "judge_report": str, "debate_history": [...]}
        trace:             节点执行记录列表 [{"key": "stock_data", "input_summary": "...", "output_summary": "...", "duration_ms": 123}, ...]
    """
    from src.agents.run_stock_agent import run_agent_logic

    trace: List[Dict] = []
    analysis_context: Dict = {"news_summary": "", "technical_view": "", "judge_report": "", "debate_history": []}

    def trace_callback(event_type: str, payload: Dict):
        """拦截 emit_callback 以构建 trace"""
        trace.append({
            "event_type": event_type,
            "payload_summary": _summarize_payload(event_type, payload),
            "timestamp_ms": int(time.time() * 1000),
        })

    try:
        # run_agent_logic 是 async 函数
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result_json, analysis_context = loop.run_until_complete(
                run_agent_logic(
                    stock_code,
                    emit_callback=trace_callback,
                    model=provider,  # 由 eval/config.yaml 的 llm.provider 控制
                )
            )
        finally:
            loop.close()
    except Exception as e:
        trace.append({
            "event_type": "fatal_error",
            "payload_summary": str(e)[:500],
            "timestamp_ms": int(time.time() * 1000),
        })
        return None, {"error": str(e)}, trace

    return result_json, analysis_context, trace


def _summarize_payload(event_type: str, payload: Dict) -> str:
    """对 emit payload 做摘要，避免 trace 过大"""
    if event_type == "ai_chunk":
        text = payload.get("text", "")
        return text[:300] + ("..." if len(text) > 300 else "")
    elif event_type == "ai_status":
        return payload.get("msg", "")
    elif event_type == "ai_finish":
        result = payload.get("result", {})
        if isinstance(result, dict):
            rec = result.get("recommendation", "") if not result.get("stock_details") else result["stock_details"][0].get("recommendation", "")
            return f"recommendation={rec}"
        return str(result)[:200]
    elif event_type == "ai_error":
        return f"error: {payload.get('msg', '')}"
    return str(payload)[:200]
