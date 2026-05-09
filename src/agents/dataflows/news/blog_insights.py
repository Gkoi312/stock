# src/agents/dataflows/news/blog_insights.py
# 从本地数据库读取已追踪博主的最新 AI 分析结果
# 用于和新闻/资金流向交叉印证，增强信号可信度
import logging

logger = logging.getLogger(__name__)

_db_instance = None


def _get_db():
    """懒加载 MySQLDatabase 单例，复用 database.py 的连接逻辑"""
    global _db_instance
    if _db_instance is None:
        try:
            from config.mysql_config import MYSQL_CONFIG
            from src.database import MySQLDatabase
            _db_instance = MySQLDatabase(MYSQL_CONFIG)
            logger.info("blog_insights: 数据库连接已初始化")
        except Exception as e:
            logger.warning(f"blog_insights: 数据库连接失败，跳过博主数据: {e}")
    return _db_instance


def get_recent_blog_insights(limit: int = 5, max_chars_per_post: int = 300) -> str:
    """
    读取最近 limit 条有 AI 分析结果的博文，格式化为文本供 LLM 使用。
    只取 ai_content 非空的条目（已分析过的）。
    失败时返回空字符串，不阻断主流程。

    返回格式：
        [博主名 MM-DD HH:MM] AI分析摘要...
    """
    db = _get_db()
    if db is None:
        return ""

    try:
        rows = db.get_analyzed_blog_posts_for_insight(limit)

        if not rows:
            logger.info("blog_insights: 暂无已分析的博主内容")
            return ""

        lines = []
        for row in rows:
            blogger    = row.get("blogger", "未知")
            ai_content = (row.get("ai_content") or "").strip()
            post_date  = row.get("post_date") or row.get("fetched_at")

            if not ai_content:
                continue

            try:
                date_str = post_date.strftime("%m-%d %H:%M") if hasattr(post_date, "strftime") else str(post_date)[:16]
            except Exception:
                date_str = ""

            snippet = ai_content[:max_chars_per_post]
            if len(ai_content) > max_chars_per_post:
                snippet += "…"

            lines.append(f"[{blogger} {date_str}] {snippet}")

        result = "\n".join(lines)
        logger.info(f"blog_insights: 载入 {len(lines)} 条博主分析")
        return result

    except Exception as e:
        logger.warning(f"blog_insights: 读取失败，跳过: {e}")
        return ""
