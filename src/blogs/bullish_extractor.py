"""
从 AI 分析报告中提取潜在看好的个股列表。
使用简单 Chain（无工具），输出严格的 JSON 格式便于解析。
"""
import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from src.agents.agent_config import get_deepseek_llm_no_thinking

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名股票信息提取助手。从给定的博主分析报告中，提取"博主和技术面都比较看好"的个股。

提取规则：
- 只提取报告中明确提到买入建议、看多信号、或操作建议为"买入/加仓/建仓"的股票
- 必须同时满足：博主看好 + 技术面支持（报告中有技术分析数据支撑）
- 每条包含：股票代码（6位数字）、股票名称、简要原因（20字以内）
- 若无符合条件的股票，输出空数组

输出格式严格为 JSON 数组，不要有任何其他内容：
[
  {"stock_code": "600036", "stock_name": "招商银行", "reason": "均线多头排列，博主建议回调买入"},
  {"stock_code": "000001", "stock_name": "平安银行", "reason": "RSI超卖，博主看好银行板块"}
]"""


class BullishExtractor:

    def __init__(self):
        self._llm = get_deepseek_llm_no_thinking()

    def extract(self, ai_content: str, blogger_name: str) -> list:
        """
        从分析报告中提取看好个股。
        返回 list of dict: [{stock_code, stock_name, reason}, ...]
        """
        if not ai_content or not ai_content.strip():
            return []

        prompt = f"博主「{blogger_name}」的分析报告：\n\n{ai_content}"
        try:
            resp = self._llm.invoke([
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ])
            raw = resp.content.strip()
            # 去除可能的 markdown 代码块包裹
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            stocks = json.loads(raw)
            if not isinstance(stocks, list):
                return []
            result = [
                s for s in stocks
                if isinstance(s, dict)
                and s.get("stock_code")
                and s.get("stock_name")
            ]
            logger.info(f"看好股票提取完成[{blogger_name}]：{len(result)} 条")
            return result
        except Exception as e:
            logger.error(f"看好股票提取失败[{blogger_name}]: {e}")
            return []
