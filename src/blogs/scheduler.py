# src/blogs/scheduler.py
# 博主内容定时拉取任务：每小时执行，时间窗口 07:00~23:00
import logging
import smtplib
import time
import traceback
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import schedule

from src.blogs.fetcher import get_new_posts
from src.blogs.agent import build_email_html
from src.blogs.react_agent import BlogReActAgent
from src.database import MySQLDatabase

logger = logging.getLogger(__name__)


class BlogScheduler:
    def __init__(self, db: MySQLDatabase, email_config: dict, quant_scheduler=None):
        self.db = db
        self.email_config = email_config
        self.is_running = False
        self._agent = BlogReActAgent(db, quant_scheduler=quant_scheduler)

    def _in_active_hours(self) -> bool:
        """判断当前是否在 07:00~23:00 活跃时间段内"""
        now = datetime.now().time()
        return datetime.strptime("07:00", "%H:%M").time() <= now <= datetime.strptime("23:00", "%H:%M").time()

    def _send_alert_email(self, blogger_name: str, url: str, error_msg: str):
        """发送博主拉取失败告警邮件"""
        html = f"""
        <html><body style="font-family:Arial,sans-serif;max-width:600px;margin:auto;padding:20px;">
        <h2 style="color:#c0392b;">⚠️ 博主数据拉取失败告警</h2>
        <hr/>
        <p><strong>博主名称：</strong>{blogger_name}</p>
        <p><strong>订阅 URL：</strong><a href="{url}">{url}</a></p>
        <p><strong>错误信息：</strong><code style="color:#c0392b;">{error_msg}</code></p>
        <p><strong>处理结果：</strong>该博主已被自动停用（is_active=0），请登录后台检查 URL 是否有效后手动重新启用。</p>
        <p style="color:#888;font-size:12px;">告警时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
        </body></html>
        """
        cfg = self.email_config
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"⚠️ 博主拉取失败：{blogger_name}"
        msg["From"] = cfg["from_addr"]
        msg["To"] = cfg["to_addr"]
        msg.attach(MIMEText(html, "html", "utf-8"))
        try:
            with smtplib.SMTP_SSL(cfg["smtp_server"], cfg["smtp_port"]) as server:
                server.login(cfg["from_addr"], cfg["password"])
                to_list = [addr.strip() for addr in cfg["to_addr"].split(",")]
                server.sendmail(cfg["from_addr"], to_list, msg.as_string())
            logger.info(f"✅ 告警邮件已发送：{blogger_name}")
        except Exception as e:
            logger.error(f"❌ 告警邮件发送失败: {e}")
            traceback.print_exc()

    def _send_email(self, html_body: str):
        """发送 HTML 邮件"""
        cfg = self.email_config
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"📰 金融博主操作指南 - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        msg["From"] = cfg["from_addr"]
        msg["To"] = cfg["to_addr"]
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        try:
            with smtplib.SMTP_SSL(cfg["smtp_server"], cfg["smtp_port"]) as server:
                server.login(cfg["from_addr"], cfg["password"])
                to_list = [addr.strip() for addr in cfg["to_addr"].split(",")]
                server.sendmail(cfg["from_addr"], to_list, msg.as_string())
            logger.info("✅ 博主分析邮件发送成功")
        except Exception as e:
            logger.error(f"❌ 邮件发送失败: {e}")

    def run_once(self):
        """执行一次完整的拉取-分析-入库-发邮件流程"""
        if not self._in_active_hours():
            logger.info("🕐 当前不在活跃时间段 (07:00~23:00)，跳过")
            return

        logger.info("🚀 开始拉取博主内容...")
        sources = self.db.get_all_blog_sources()
        active_sources = [s for s in sources if s.get("is_active", 1)]

        if not active_sources:
            logger.info("没有启用的博主来源，跳过")
            return

        all_new_posts = []
        for source in active_sources:
            try:
                new_posts = get_new_posts(self.db, source)
            except RuntimeError as e:
                error_msg = str(e)
                logger.error(f"❌ 博主[{source['name']}] 重试后仍失败，停用并发送告警: {error_msg}")
                self.db.deactivate_blog_source_on_error(source["id"], error_msg)
                self._send_alert_email(source["name"], source["url"], error_msg)
                continue
            for post in new_posts:
                post_db_id = self.db.insert_blog_post(
                    source_id=source["id"],
                    post_id=post["post_id"],
                    content=post["content"],
                    post_date=post["post_date"],
                )
                if post_db_id:
                    all_new_posts.append({
                        "id": post_db_id,
                        "source_id": source["id"],
                        "content": post["content"],
                        "blogger_name": source["name"],
                        "post_date": post["post_date"],
                    })

        if not all_new_posts:
            logger.info("本次无新内容，不发邮件")
            return

        logger.info(f"📊 共 {len(all_new_posts)} 篇新博文，开始 ReAct Agent 分析...")
        analyzed = self._agent.analyze_batch(all_new_posts)

        for post in analyzed:
            if post.get("ai_content"):
                self.db.update_blog_post_ai_content(post["id"], post["ai_content"])

        html = build_email_html(analyzed)
        self._send_email(html)

    def start(self):
        """启动定时任务，每小时执行一次"""
        self.is_running = True
        schedule.every(1).hours.do(self.run_once)
        logger.info("📅 博主监控调度器已启动，每小时执行一次")
        self.run_once()
        while self.is_running:
            schedule.run_pending()
            time.sleep(30)

    def stop(self):
        self.is_running = False
        logger.info("🛑 博主监控调度器已停止")
