# src/blogs/agent.py
# 对博文内容进行 AI 分析，输出具体金融操作指南
import logging
from collections import defaultdict
from typing import List, Dict

from src.agents.agent_config import get_deepseek_llm

logger = logging.getLogger(__name__)


def analyze_post(content: str, blogger_name: str, llm=None) -> str:
    """对单篇博文进行 AI 分析，返回金融操作指南文本。"""
    _llm = llm or get_deepseek_llm()
    prompt = f"""
你是一名专业的 A 股投资顾问。以下是金融博主「{blogger_name}」发布的一篇内容：

【博文内容】
{content}

请基于博文内容，给出一份简洁的金融操作指南，格式如下：
1. 核心观点（不超过 200 字）
2. 支持观点的论据
3. 涉及标的（股票/行业/板块，如未提及则填"无"）
4. 具体操作建议（买入/卖出/观望，以及具体板块，不超过 150 字）
5. 风险提示（不超过 50 字）

请用中文回答，语言简洁专业，不要包含任何 Markdown 标记。
"""
    try:
        response = _llm.invoke(prompt)
        return response.content.strip()
    except Exception as e:
        logger.error(f"❌ AI 分析失败: {e}")
        return ""


def analyze_batch(posts: List[Dict], llm=None) -> List[Dict]:
    """
    批量分析博文列表，返回带 ai_content 的列表。
    posts 格式: [{id, source_id, content, blogger_name}, ...]
    """
    _llm = llm or get_deepseek_llm()
    results = []
    for post in posts:
        logger.info(f"🤖 正在分析博文 id={post['id']} 博主={post['blogger_name']}")
        ai_content = analyze_post(post["content"], post["blogger_name"], llm=_llm)
        results.append({**post, "ai_content": ai_content})
    return results


def build_email_html(analyzed_posts: List[Dict]) -> str:
    """将分析结果组装成邮件 HTML 正文。"""
    import markdown as _md

    if not analyzed_posts:
        return "<p>本次无新内容更新。</p>"

    grouped: dict = defaultdict(list)
    for post in analyzed_posts:
        grouped[post["blogger_name"]].append(post)

    html_parts = ["""
    <html><body style="font-family:Arial,sans-serif;max-width:800px;margin:auto;padding:20px;">
    <h2 style="color:#2c3e50;">📰 金融博主每日操作指南</h2>
    <hr/>
    """]

    for blogger, posts in grouped.items():
        html_parts.append(f'<h3 style="color:#34495e;">🧑‍💼 {blogger}</h3>')
        for post in posts:
            ai = _md.markdown(post.get("ai_content", ""), extensions=["extra", "nl2br"])
            original = post.get("content", "")[:200].replace("\n", " ")
            post_date = post.get("post_date")
            if post_date:
                from datetime import timedelta
                if hasattr(post_date, "strftime"):
                    post_date_bj = post_date + timedelta(hours=8)
                    date_str = post_date_bj.strftime("%Y-%m-%d %H:%M")
                else:
                    date_str = str(post_date)
            else:
                date_str = "未知"
            html_parts.append(f"""
            <div style="border:1px solid #ddd;border-radius:8px;padding:15px;margin:10px 0;">
                <p style="color:#aaa;font-size:11px;margin:0 0 6px 0;">🕐 发布时间：{date_str}</p>
                <p style="color:#888;font-size:12px;margin:0 0 8px 0;">原文摘要：{original}...</p>
                <div style="background:#f0f8ff;padding:12px;border-radius:6px;line-height:1.7;">
                    <strong>📊 AI 操作指南：</strong>
                    <div style="margin-top:8px;">{ai}</div>
                </div>
            </div>
            """)

    html_parts.append("</body></html>")
    return "".join(html_parts)
