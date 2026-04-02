from ..schemas import Agent_Stock_State
from ..agent_config import llm as default_llm
import logging

logger = logging.getLogger(__name__)


def technical_analyst_node(state: Agent_Stock_State):
    """
    [技术面分析 Agent] 基于量化指标和历史 K 线数据生成技术面研判结论

    读取 state:  stock_data (最近分析信号), history_records (近 30 日技术指标)
    写入 state:  technical_view (技术面分析文本，供 bull/bear/judge/analyst 节点使用)
    """
    stock_data = state.get("stock_data", [])
    history_records = state.get("history_records", [])

    if not stock_data and not history_records:
        logger.warning("⚠️ technical_analyst_node: stock_data 和 history_records 均为空，跳过技术分析。")
        return {"technical_view": "暂无技术指标数据，无法进行技术面分析。"}

    prompt = f"""
你是一名资深 A 股技术分析师，擅长从 K 线形态、量价关系和技术指标中判断趋势与拐点。

请基于以下两组数据，给出该股当前的技术面研判：

【最近分析信号】（来自量化系统，包含信号类型、信号强度、当前价格）：
{stock_data}

【近 30 日技术指标明细】（字段：calc_date, open, high, low, close, volume, ma5, ma10, ma20, ma60, rsi, macd, boll_upper, boll_middle, boll_lower, atr）：
{history_records}

分析要求：
1. **趋势判断**：结合均线（MA5/10/20/60）排列方向，判断当前处于上升/震荡/下降趋势。
2. **动量与超买超卖**：分析 RSI 当前位置（>70 超买，<30 超卖），结合 MACD 金叉/死叉信号。
3. **布林通道**：判断价格相对于 boll_upper/middle/lower 的位置，识别突破或收敛信号。
4. **量价配合**：观察近期成交量与价格变动是否同向，验证趋势有效性。
5. **波动风险**：参考 ATR 评估当前波动率水平，给出合理的短期止损参考幅度。
6. **综合结论**：给出"看多 / 中性 / 看空"的明确技术面倾向，并说明核心依据（不超过 150 字）。

请用中文回答，语言简洁专业，直接输出分析文本，不要包含 JSON 格式或 Markdown 标记。
"""

    try:
        _llm = state.get("llm") or default_llm
        response = _llm.invoke(prompt)
        technical_view = response.content.strip()
        logger.info(f"✅ 技术面分析完成，长度: {len(technical_view)}")
        return {"technical_view": technical_view}
    except Exception as e:
        logger.error(f"❌ 技术面分析失败: {e}")
        return {"technical_view": "技术面分析服务暂时不可用。"}
