# src/agents/dataflows/news/blog_insights.py
import logging
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)


def get_recent_blog_insights(
    blogger_name: Optional[str] = None,
    keyword: Optional[str] = None,
    days: int = 3,
    limit: int = 10,
    max_chars_per_post: int = 500,
) -> str:
    """
    从数据库读取已分析的博主摘要，支持按博主名和关键词过滤。

    参数：
        blogger_name: 博主名称，None 表示不限
        keyword:      关键词（股票名/代码/板块），用于在 ai_content 中过滤，None 表示不限
        days:         只取最近 N 天内的博文，默认 3 天
        limit:        最多返回条数
        max_chars_per_post: 每条 ai_content 截取字符数

    返回格式：
        [博主名 MM-DD HH:MM] 摘要...
    """
    try:
        from src.db.engine import get_db_session
        from src.db.mappers.blog_mapper import BlogPostMapper

        mapper = BlogPostMapper()
        since = datetime.now() - timedelta(days=days)

        with get_db_session() as session:
            posts = mapper.get_recent_analyzed(session, since_date=since, limit=limit * 3)

        if not posts:
            logger.info("blog_insights: 暂无已分析的博主内容")
            return ""

        lines = []
        for post in posts:
            blogger = (post.get("blogger_name") or "未知").strip()
            ai_content = (post.get("ai_content") or "").strip()
            if not ai_content:
                continue

            # 博主名过滤
            if blogger_name and blogger_name not in blogger:
                continue

            # 关键词过滤（在 ai_content 或 opinion_summary 中搜索）
            if keyword:
                haystack = ai_content + (post.get("opinion_summary") or "")
                if keyword not in haystack:
                    continue

            ts = post.get("post_date")
            try:
                date_str = ts.strftime("%m-%d %H:%M") if hasattr(ts, "strftime") else str(ts)[:16]
            except Exception:
                date_str = ""

            snippet = ai_content[:max_chars_per_post]
            if len(ai_content) > max_chars_per_post:
                snippet += "…"

            lines.append(f"[{blogger} {date_str}] {snippet}")
            if len(lines) >= limit:
                break

        logger.info(f"blog_insights: 返回 {len(lines)} 条（blogger={blogger_name}, keyword={keyword}）")
        return "\n\n".join(lines)

    except Exception as e:
        logger.warning(f"blog_insights: 读取失败，跳过: {e}")
        return ""
