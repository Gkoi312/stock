# src/blogs/fetcher.py
# RSSHub HTTP 拉取 + XML 解析 + 去重逻辑
import logging
import random
import re
import threading
import time
from datetime import datetime
from typing import List, Dict

import feedparser
import requests

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; QuanlaiBot/1.0)",
    "Accept": "application/rss+xml, application/xml, text/xml",
}

DATE_PATTERN = re.compile(r'[A-Z][a-z]{2}, \d{2} [A-Z][a-z]{2} \d{4} \d{2}:\d{2}:\d{2} GMT')
LINK_PATTERN = re.compile(r'https?://[^\s<"]+')


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text).strip()


def _parse_date(date_str: str) -> datetime:
    try:
        return datetime.strptime(date_str, "%a, %d %b %Y %H:%M:%S GMT")
    except Exception:
        return datetime.now()


def _parse_rsshub_text(raw: str) -> List[Dict]:
    """
    解析 RSSHub 返回的非标准拼接文本格式。
    结构规律：日期作为每篇博文的结尾分隔符，第一个日期前是频道头部信息。
    """
    dates = DATE_PATTERN.findall(raw)
    parts = DATE_PATTERN.split(raw)

    if len(dates) < 2:
        return []

    # parts[0] = 频道头部，parts[1..] 与 dates[1..] 一一对应为博文内容
    posts = []
    for i, (date_str, content_raw) in enumerate(zip(dates[1:], parts[1:])):
        content_clean = _strip_html(content_raw)

        # 从内容中提取第一个 http 链接作为 post_id
        links = LINK_PATTERN.findall(content_raw)
        post_id = links[0] if links else f"post_{i}_{date_str}"

        # 去掉内容末尾残留的链接文字
        content_text = LINK_PATTERN.sub("", content_clean).strip()

        if not content_text:
            continue

        posts.append({
            "post_id": post_id,
            "title": "",
            "content": content_text,
            "post_date": _parse_date(date_str),
        })

    return posts


def _parse_with_feedparser(raw: str) -> List[Dict]:
    """尝试用 feedparser 解析标准 RSS/Atom 格式"""
    feed = feedparser.parse(raw)
    if feed.bozo or not feed.entries:
        return []

    posts = []
    for entry in feed.entries:
        post_id = entry.get("id") or entry.get("link", "")
        title = entry.get("title", "")
        content_list = entry.get("content", [])
        raw_content = content_list[0].get("value", "") if content_list else entry.get("summary", "")
        content = _strip_html(raw_content)
        full_text = f"{title}\n{content}".strip() if title else content

        published = entry.get("published_parsed") or entry.get("updated_parsed")
        post_date = datetime(*published[:6]) if published else datetime.now()

        posts.append({
            "post_id": post_id,
            "title": title,
            "content": full_text,
            "post_date": post_date,
        })

    return posts


def fetch_feed(url: str, timeout: int = 10, max_retries: int = 2) -> List[Dict]:
    """
    拉取 RSSHub 地址，返回博文列表。重试 max_retries 次后仍失败则抛出异常。
    每条格式：{post_id, title, content, post_date}
    """
    last_error = None
    for attempt in range(1, max_retries + 2):  # 1次正常 + 2次重试
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            resp.raise_for_status()

            raw = resp.text
            posts = _parse_with_feedparser(raw)
            if posts:
                logger.info(f"✅ [{url}] feedparser 解析成功，共 {len(posts)} 条")
                return posts

            posts = _parse_rsshub_text(raw)
            logger.info(f"✅ [{url}] 文本解析，共 {len(posts)} 条")
            return posts

        except Exception as e:
            last_error = e
            if attempt <= max_retries:
                wait = attempt * 3  # 3s、6s 递增等待
                logger.warning(f"⚠️ 第{attempt}次拉取失败 [{url}]，{wait}s 后重试: {e}")
                time.sleep(wait)
            else:
                logger.error(f"❌ 重试{max_retries}次后仍失败 [{url}]: {e}")

    raise RuntimeError(f"{last_error}")


DOUYIN_API_URL = "http://8.130.20.115:8788/douyin"

# 限制并发：同时只允许 1 个抖音请求，避免触发风控
_douyin_semaphore = threading.Semaphore(1)


def fetch_douyin(source: Dict) -> List[Dict]:
    """
    调用本地 douyin-downloader HTTP 服务（server.py）拉取抖音博主最新视频。
    服务地址：http://localhost:8788/douyin
    返回：[{video_id, content, create_time}, ...]
    """
    url  = source["url"]
    name = source["name"]

    with _douyin_semaphore:
        time.sleep(random.uniform(5, 15))  # 拿到锁后随机等待，模拟人工间隔
        logger.info(f"▶️ 抖音博主[{name}] 开始拉取...")
        try:
            resp = requests.post(
                DOUYIN_API_URL,
                json={"url": url, "name": name},
                timeout=300,
            )
            resp.raise_for_status()
        except requests.exceptions.ConnectionError:
            raise RuntimeError(f"douyin-downloader 服务未启动，请先运行 server.py（{DOUYIN_API_URL}）")
        except requests.exceptions.Timeout:
            raise RuntimeError(f"抖音拉取超时（300s）[{name}]")
        except requests.exceptions.HTTPError as e:
            raise RuntimeError(f"douyin-downloader 服务异常[{name}]: {e}")

        raw: List[Dict] = resp.json()

    posts = []
    for item in raw:
        video_id = str(item.get("video_id", "")).strip()
        content  = (item.get("content") or "").strip()
        ct       = str(item.get("create_time", ""))
        if not video_id or not content:
            continue
        try:
            post_date = datetime.fromisoformat(ct)
        except Exception:
            post_date = datetime.now()
        posts.append({
            "post_id":   video_id,
            "title":     "",
            "content":   content,
            "post_date": post_date,
        })

    logger.info(f"✅ 抖音博主[{name}] 拉取到 {len(posts)} 条内容")
    return posts


def get_new_posts(db, source: Dict) -> List[Dict]:
    """
    对比数据库已有 post_id，只返回新博文。
    source 格式: {id, name, url, platform}
    """
    if source.get("platform") == "抖音":
        all_posts = fetch_douyin(source)
    else:
        all_posts = fetch_feed(source["url"])

    if not all_posts:
        return []

    existing_ids = db.get_existing_post_ids(source["id"])
    new_posts = [p for p in all_posts if p["post_id"] not in existing_ids]
    logger.info(f"📰 博主[{source['name']}] 新增 {len(new_posts)}/{len(all_posts)} 条")
    return new_posts
