"""
博主分析服务：独立运行，不依赖 app.py 启动。

两阶段流程：
  Phase 1 — 并发拉取（io_pool）：所有博主并发拉取，全部完成后进入 Phase 2。
  Phase 2 — 独立 pipeline（ai_pool）：每篇博文独立线程，完成 分析→状态更新→发邮件。

状态流转（per post）：
  0(未分析) → 1(分析中) → 2(分析完成) → 4(待发邮件) → 5(邮件成功)
                        ↘ 3(分析失败)              ↘ 6(邮件失败)
"""
import logging
import time
from concurrent.futures import wait as futures_wait
from datetime import datetime

import requests
import schedule

from src.blogs.agent import build_email_html
from src.blogs.bullish_extractor import BullishExtractor
from src.blogs.fetcher import get_new_posts
from src.blogs.opinion_extractor import OpinionExtractor
from src.blogs.react_agent import BlogReActAgent
from src.database import MySQLDatabase
from src.db import get_db_session
from src.db.mappers.blog_mapper import BlogPostMapper
from src.db.mappers.bullish_mapper import BullishStockMapper
from src.utils.task_pool import AppTaskPool

logger = logging.getLogger(__name__)

APP_BASE_URL = "http://localhost:5000/api/internal"

_blog_mapper = BlogPostMapper()
_bullish_mapper = BullishStockMapper()


class BlogAnalysisService:

    def __init__(self, db: MySQLDatabase, app_base_url: str = APP_BASE_URL):
        self.db = db
        self._app_base_url = app_base_url.rstrip("/")
        self._pool = AppTaskPool(io_workers=4, ai_workers=2)
        self._agent = BlogReActAgent(db)
        self._extractor = OpinionExtractor()
        self._bullish_extractor = BullishExtractor()
        self._running = False

    # ── 生命周期 ──────────────────────────────────────────────────────

    def start(self):
        self._running = True
        schedule.every(1).hours.do(self._run_once)
        logger.info("BlogAnalysisService 已启动，每小时执行一次")
        self._run_once()
        while self._running:
            schedule.run_pending()
            time.sleep(30)

    def stop(self):
        self._running = False
        self._pool.shutdown(wait=False)
        logger.info("BlogAnalysisService 已停止")

    # ── 主流程 ────────────────────────────────────────────────────────

    def _run_once(self):
        if not self._in_active_hours():
            logger.info("当前不在活跃时间段 (07:00~23:00)，跳过")
            return

        sources = [s for s in self.db.get_all_blog_sources() if s.get("is_active", 1)]
        if not sources:
            logger.info("没有启用的博主来源，跳过")
            return

        # ── Phase 1：并发拉取，等全部完成 ────────────────────────────
        logger.info(f"Phase 1：并发拉取 {len(sources)} 个博主...")
        fetch_futures = {
            self._pool.submit("io", self._fetch_source, source,
                              name=f"拉取-{source['name']}"): source
            for source in sources
        }
        futures_wait(fetch_futures)  # 等所有拉取完成再进入 Phase 2

        all_new_posts = []
        for future, _ in fetch_futures.items():
            try:
                posts = future.result()
                if posts:
                    all_new_posts.extend(posts)
            except Exception:
                pass  # 拉取失败已在 _fetch_source 内处理

        # 补捞过去 12 小时内未分析 / 失败的博文（去重已在 Phase 1 新增的 id）
        new_ids = {p["id"] for p in all_new_posts}
        with get_db_session() as session:
            db_posts = _blog_mapper.get_unanalyzed_recent(session, hours=12)
            for p in db_posts:
                if p.id not in new_ids:
                    all_new_posts.append({
                        "id": p.id,
                        "source_id": p.source_id,
                        "content": p.content,
                        "blogger_name": p.source.name,
                        "post_date": p.post_date,
                    })

        if not all_new_posts:
            logger.info("Phase 1 完成，无待分析内容")
            return

        # ── Phase 2：提交前批量置 status=1，防止下轮重复捞取 ─────────
        post_ids = [p["id"] for p in all_new_posts]
        with get_db_session() as session:
            _blog_mapper.batch_update_status(session, post_ids, 1)

        logger.info(f"Phase 2：提交 {len(all_new_posts)} 篇博文到分析队列（含 DB 补捞）...")
        for post in all_new_posts:
            self._pool.submit("ai", self._run_pipeline, post,
                              name=f"pipeline-{post['blogger_name']}-{post['id']}")

    # ── Phase 1 子任务：拉取单个博主 ─────────────────────────────────

    def _fetch_source(self, source: dict) -> list:
        try:
            new_posts = get_new_posts(self.db, source)
        except RuntimeError as e:
            error_msg = str(e)
            logger.error(f"博主[{source['name']}] 拉取失败: {error_msg}")
            self.db.deactivate_blog_source_on_error(source["id"], error_msg)
            self._notify("alert", {
                "service": "博主分析服务",
                "content": f"博主【{source['name']}】拉取失败，已自动停用。\n\nURL：{source['url']}\n\n错误：{error_msg}",
            })
            return []

        result = []
        for post in new_posts:
            post_db_id = self.db.insert_blog_post(
                source_id=source["id"],
                post_id=post["post_id"],
                content=post["content"],
                post_date=post["post_date"],
            )
            if post_db_id:
                result.append({
                    "id": post_db_id,
                    "source_id": source["id"],
                    "content": post["content"],
                    "blogger_name": source["name"],
                    "post_date": post["post_date"],
                })
        return result

    # ── Phase 2 子任务：单篇博文完整 pipeline ────────────────────────

    def _run_pipeline(self, post: dict):
        post_id = post["id"]
        blogger_name = post["blogger_name"]
        content = post["content"]

        # 写入博主名称冗余字段
        with get_db_session() as session:
            _blog_mapper.update_blogger_name(session, post_id, blogger_name)

        # status → 1（分析中）
        with get_db_session() as session:
            _blog_mapper.update_status(session, post_id, 1)

        # Step 1：观点提取（简单 Chain，无工具）
        opinion_summary = self._extractor.extract(content, blogger_name)
        if opinion_summary:
            with get_db_session() as session:
                _blog_mapper.update_opinion_summary(session, post_id, opinion_summary)

        # Step 2：ReAct 分析（传入观点摘要作为上下文）
        enriched_post = {**post, "opinion_summary": opinion_summary}
        try:
            analyzed = self._agent.analyze_batch([enriched_post])
            result = analyzed[0] if analyzed else post
            ai_content = result.get("ai_content", "")
        except Exception as e:
            logger.error(f"博文[{post_id}] AI 分析失败: {e}")
            with get_db_session() as session:
                _blog_mapper.update_status(session, post_id, 3)
            return

        # status → 2，写入分析结果
        with get_db_session() as session:
            _blog_mapper.update_ai_content(session, post_id, ai_content)  # 内部已 set status=2

        # Step 3：提取看好个股写入 blog_bullish_stocks
        bullish_stocks = self._bullish_extractor.extract(ai_content, blogger_name)
        if bullish_stocks:
            post_date = post.get("post_date")
            record_date = post_date.date() if hasattr(post_date, "date") else datetime.today().date()
            records = [
                {
                    "post_id": post_id,
                    "blogger_name": blogger_name,
                    "stock_code": s["stock_code"],
                    "stock_name": s["stock_name"],
                    "date": record_date,
                    "reason": s.get("reason", ""),
                }
                for s in bullish_stocks
            ]
            with get_db_session() as session:
                _bullish_mapper.batch_insert(session, records)
            logger.info(f"博文[{post_id}] 写入看好股票 {len(records)} 条")

        # 4 → 待发邮件
        with get_db_session() as session:
            _blog_mapper.update_status(session, post_id, 4)

        # 通知 app 发邮件
        html = build_email_html([{**post, "ai_content": ai_content}])
        resp_ok = self._notify("blog-done", {"html": html, "post_count": 1})

        # 5/6 → 邮件结果
        final_status = 5 if resp_ok else 6
        with get_db_session() as session:
            _blog_mapper.update_status(session, post_id, final_status)

        logger.info(f"博文[{post_id}] pipeline 完成，最终状态={final_status}")

    # ── 通知 app ──────────────────────────────────────────────────────

    def _notify(self, endpoint: str, payload: dict) -> bool:
        url = f"{self._app_base_url}/{endpoint}"
        try:
            resp = requests.post(url, json=payload, timeout=10)
            if not resp.ok:
                logger.error(f"通知 app [{endpoint}] 失败: {resp.status_code} {resp.text}")
            return resp.ok
        except Exception as e:
            logger.error(f"通知 app [{endpoint}] 异常: {e}")
            return False

    # ── 工具方法 ──────────────────────────────────────────────────────

    @staticmethod
    def _in_active_hours() -> bool:
        now = datetime.now().time()
        return datetime.strptime("07:00", "%H:%M").time() <= now <= datetime.strptime("23:00", "%H:%M").time()
