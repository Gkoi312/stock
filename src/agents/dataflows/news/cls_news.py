# src/agents/dataflows/news/cls_news.py
# 东方财富股票新闻（akshare stock_news_em）
import logging

import akshare as ak

logger = logging.getLogger(__name__)


def get_cls_news(keyword: str = "A股", limit: int = 20) -> str:
    """
    通过东方财富拉取与 keyword 相关的新闻，返回格式化文本。
    每条格式：[发布时间] 来源 标题\n摘要
    失败时返回空字符串。超时由调用方通过 socket.setdefaulttimeout 控制。
    """
    try:
        df = ak.stock_news_em(symbol=keyword)
        if df is None or df.empty:
            logger.warning(f"东方财富新闻返回空数据: {keyword}")
            return ""

        df = df.head(limit)
        lines = []
        for _, row in df.iterrows():
            time_str = str(row.get("发布时间", ""))[:16]
            source = str(row.get("文章来源", ""))
            title = str(row.get("新闻标题", "")).strip()
            content = str(row.get("新闻内容", "")).strip()[:150]
            lines.append(f"[{time_str}]【{source}】{title}\n{content}")

        logger.info(f"东方财富新闻[{keyword}]: 共 {len(lines)} 条")
        return "\n---\n".join(lines)

    except Exception as e:
        logger.warning(f"东方财富新闻获取失败: {e}")
        return ""
