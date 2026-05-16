"""
博主观点提取器：从原始博文中提取结构化投资观点。
使用简单 Chain（无工具），速度快，专注于信息抽取。
"""
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from src.agents.agent_config import get_deepseek_llm_no_thinking

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一名专业的股票分析助手，擅长从博主发言中提取投资观点。

提取规则：
- 每条观点一行，格式严格如下：
  观点N. [短期/中期/长期][看好/看空][板块或股票名称]，原因：[简要原因，20字以内]
- 时间维度判断：提到"今天/近期/短线" → 短期；"几个月/季度" → 中期；"长期持有/趋势" → 长期；不明确 → 短期
- 只提取有明确方向的观点，模糊表述不算
- 若无明确投资观点，输出：暂无明确投资观点
- 最多提取5条，按重要程度排序
- 不要输出任何其他内容，只输出观点列表"""


class OpinionExtractor:

    def __init__(self):
        self._llm = get_deepseek_llm_no_thinking()

    def extract(self, content: str, blogger_name: str) -> str:
        """
        从博文中提取结构化观点摘要。
        返回格式：
          观点1. 短期看好新能源板块，原因：政策+资金双驱动
          观点2. 中期看空地产板块，原因：库存高企需求疲软
        """
        prompt = f"博主「{blogger_name}」发布的内容：\n\n{content}"
        try:
            resp = self._llm.invoke([
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ])
            result = resp.content.strip()
            logger.info(f"观点提取完成[{blogger_name}]：{result[:80]}...")
            return result
        except Exception as e:
            logger.error(f"观点提取失败[{blogger_name}]: {e}")
            return ""
