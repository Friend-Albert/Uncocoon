import re
from datetime import datetime
from time import mktime
from typing import Any, Dict, List, Optional, Tuple

import feedparser
import requests

from uncocoon.config import get_config_manager
from uncocoon.logger_config import logger
from uncocoon.storage.deduplication_db import DeduplicationService


class DataFetcher:
    """
    负责从配置的 RSS 源获取和预处理新闻文章。
    """

    def __init__(self, deduplication_service: DeduplicationService):
        """
        初始化 DataFetcher 实例。

        Args:
            deduplication_service (DeduplicationService): 统一的去重服务实例。
        """
        self.deduplication_service = deduplication_service
        self.session_rss_feeds: Optional[List[str]] = None

    def _clean_html_content(self, html_text: str) -> str:
        """
        从给定的字符串中清除 HTML 标签和实体。
        """
        if not html_text:
            return ""
        text = re.sub(r"<[^>]*>", "", html_text)
        text = re.sub(r"&nbsp;", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"&amp;", "&", text, flags=re.IGNORECASE)
        text = re.sub(r"&lt;", "<", text, flags=re.IGNORECASE)
        text = re.sub(r"&gt;", ">", text, flags=re.IGNORECASE)
        text = re.sub(r"&quot;", '"', text, flags=re.IGNORECASE)
        text = re.sub(r"&apos;", "'", text, flags=re.IGNORECASE)
        text = re.sub(r"&(#x[0-9a-fA-F]+|[a-zA-Z0-9]+);", "", text)
        return text.strip()

    def _article_passes_filter(self, article_content: str) -> bool:
        """
        根据预设的关键词列表，检查文章内容是否通过过滤。
        """
        config_manager = get_config_manager()
        filter_keywords = config_manager.get("filter_keywords", [])
        if not filter_keywords:
            return True
        content_lower = article_content.lower()
        return any(keyword.lower() in content_lower for keyword in filter_keywords)

    def check_feeds(self) -> Tuple[List[str], List[str]]:
        """
        验证所有配置的 RSS 源的可用性。
        """
        # ... (此方法无需修改，保持原样) ...
        successful_feeds = []
        failed_feeds = []
        config_manager = get_config_manager()
        rss_feeds = config_manager.get("rss_feeds", [])
        logger.info(f"开始检查 {len(rss_feeds)} 个 RSS 源的可用性...")
        for feed_url in rss_feeds:
            try:
                response = requests.get(feed_url, timeout=10)
                response.raise_for_status()
                content = response.content.decode(response.encoding or "utf-8", errors="ignore")
                content = re.sub(r"&(#x[0-9a-fA-F]+|[a-zA-Z0-9]+);", "", content)
                feed = feedparser.parse(content)
                if feed.bozo:
                    logger.warning(f"RSS 源 {feed_url} 格式不正确: {feed.bozo_exception}")
                successful_feeds.append(feed_url)
            except Exception as e:
                logger.warning(f"检查 RSS 源失败: {feed_url} - 错误: {e}")
                failed_feeds.append(feed_url)
        return successful_feeds, failed_feeds

    def get_new_articles(self) -> List[Dict[str, Any]]:
        """
        从所有配置的 RSS 源中获取新文章，并应用过滤器和新的两阶段去重逻辑。
        """
        all_new_articles: List[Dict[str, Any]] = []
        links_in_this_run: set[str] = set()  # 用于跟踪本次运行中已遇到的链接，实现批次内去重
        if self.session_rss_feeds is not None:
            feeds_to_fetch = self.session_rss_feeds
        else:
            feeds_to_fetch = get_config_manager().get("rss_feeds", [])
        logger.info(f"开始从 {len(feeds_to_fetch)} 个 RSS 源获取文章...")

        for feed_url in feeds_to_fetch:
            try:
                headers = {
                    "User-Agent": "Mozilla/5.0 (compatible; Feedly/1.0; +http://www.feedly.com/fetcher.html)",
                    "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, "
                    "text/xml;q=0.8, */*;q=0.5",
                }
                response = requests.get(feed_url, headers=headers, timeout=10)
                response.raise_for_status()
                content = response.content.decode(response.encoding or "utf-8", errors="ignore")
                feed = feedparser.parse(content)

                if feed.bozo:
                    logger.info(f"RSS 源 {feed_url} 格式不规范 (bozo error): {feed.bozo_exception}")

                for entry in feed.entries:
                    title = self._clean_html_content(entry.get("title", "N/A"))
                    link = entry.get("link", "")
                    if not link:
                        continue

                    summary = self._clean_html_content(entry.get("summary", ""))
                    description = self._clean_html_content(entry.get("description", summary))
                    content_for_filter = f"{title} {summary} {description}"
                    if not self._article_passes_filter(content_for_filter):
                        logger.debug(f"文章不含关键词，跳过: {title}")
                        continue

                    # --- 新的三阶段去重检查 ---
                    # 阶段一: 检查本次运行中是否已见过该链接 (内存检查，最快)
                    if link in links_in_this_run:
                        logger.debug(f"文章在本次运行中已存在，跳过: {title}")
                        continue

                    # 阶段二和三: 调用统一去重服务 (持久化链接检查 + 内存内容缓存检查)
                    content_to_hash = f"{title} {summary}"
                    if self.deduplication_service.is_duplicate(link, content_to_hash):
                        continue

                    # --- 通过所有检查，是新文章 ---
                    published_date = datetime.now()
                    if hasattr(entry, "published_parsed") and entry.published_parsed:
                        published_date = datetime.fromtimestamp(mktime(entry.published_parsed))

                    article = {
                        "title": title,
                        "link": link,
                        "summary": summary,
                        "content": entry.get("description", summary),
                        "published_date": published_date,
                    }
                    all_new_articles.append(article)

                    # 将新文章添加到批次内缓存，以供后续比对
                    links_in_this_run.add(link)
                    # 仅更新内容缓存（不写入持久化去重数据库）
                    self.deduplication_service.add_to_cache(content_to_hash)

            except Exception as e:
                logger.error(f"错误：处理 RSS 源 {feed_url} 时发生错误: {e}")
                continue

        logger.info(f"获取完成。共找到 {len(all_new_articles)} 篇通过所有去重检查的新文章。")
        return all_new_articles
