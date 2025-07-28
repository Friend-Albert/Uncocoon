# /Users/carpediem/project/SmartBrief/data_fetcher.py

import re
from datetime import datetime
from time import mktime
from typing import Any, Dict, List, Optional, Tuple

import feedparser
import requests

from uncocoon.config import get_config_manager

# 导入共享的 logger
from uncocoon.logger_config import logger


class DataFetcher:
    """
    负责从配置的 RSS 源获取和预处理新闻文章。

    该类的核心职责是从一个或多个 RSS 订阅源抓取最新的新闻条目，
    并根据用户在配置文件中设定的关键词（可选）进行初步筛选。
    """

    def __init__(self, deduplication_db: Any):
        """
        初始化 DataFetcher 实例。

        Args:
            deduplication_db (Any): DeduplicationDB 实例，用于检查文章链接是否已存在。
        """
        self.deduplication_db = deduplication_db
        # 此列表可由启动检查临时覆盖
        self.session_rss_feeds: Optional[List[str]] = None

    def _clean_html_content(self, html_text: str) -> str:
        """
        从给定的字符串中清除 HTML 标签和实体。
        Args:
            html_text (str): 要清洗的 HTML 字符串。
        Returns:
            str: 清洗后的文本。
        """
        if not html_text:
            return ""
        # 移除 HTML 标签
        text = re.sub(r"<[^>]*>", "", html_text)
        # 解码常见的 HTML 实体
        text = re.sub(r"&nbsp;", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"&amp;", "&", text, flags=re.IGNORECASE)
        text = re.sub(r"&lt;", "<", text, flags=re.IGNORECASE)
        text = re.sub(r"&gt;", ">", text, flags=re.IGNORECASE)
        text = re.sub(r"&quot;", '"', text, flags=re.IGNORECASE)
        text = re.sub(r"&apos;", "'", text, flags=re.IGNORECASE)
        # 移除其他实体，如 &#...;
        text = re.sub(r"&(#x[0-9a-fA-F]+|[a-zA-Z0-9]+);", "", text)
        return text.strip()

    def _article_passes_filter(self, article_content: str) -> bool:
        """
        根据预设的关键词列表，检查文章内容是否通过过滤。

        Args:
            article_content (str): 待检查的文章内容，通常是标题和摘要的组合。

        Returns:
            bool: 如果关键词列表为空或文章内容包含任一关键词，则返回 True。
                  否则返回 False。
        """
        config_manager = get_config_manager()
        filter_keywords = config_manager.get("filter_keywords", [])
        # 如果配置文件中没有提供 filter_keywords，则认为所有文章都通过过滤
        if not filter_keywords:
            return True

        # 将文章内容转换为小写，以进行不区分大小写的关键词匹配
        content_lower = article_content.lower()

        # 检查是否有任何一个关键词（同样转为小写）出现在小写的文章内容中
        return any(keyword.lower() in content_lower for keyword in filter_keywords)

    def check_feeds(self) -> Tuple[List[str], List[str]]:
        """
        验证所有配置的 RSS 源的可用性。

        Returns:
            一个包含两个列表的元组: (successful_feeds, failed_feeds)
        """
        successful_feeds = []
        failed_feeds = []
        config_manager = get_config_manager()
        rss_feeds = config_manager.get("rss_feeds", [])
        logger.info(f"开始检查 {len(rss_feeds)} 个 RSS 源的可用性...")
        for feed_url in rss_feeds:
            try:
                # 我们只需要看是否能解析它，不需要处理条目
                response = requests.get(feed_url, timeout=10)
                response.raise_for_status()  # 检查 HTTP 错误

                content = response.content.decode(
                    response.encoding or "utf-8", errors="ignore"
                )

                # 预处理：替换常见的非标准 HTML 实体
                content = re.sub(r"&nbsp;", " ", content, flags=re.IGNORECASE)
                content = re.sub(r"&amp;", "&", content, flags=re.IGNORECASE)
                content = re.sub(r"&lt;", "<", content, flags=re.IGNORECASE)
                content = re.sub(r"&gt;", ">", content, flags=re.IGNORECASE)
                content = re.sub(r"&quot;", '"', content, flags=re.IGNORECASE)
                content = re.sub(r"&apos;", "'", content, flags=re.IGNORECASE)
                content = re.sub(r"&(#x[0-9a-fA-F]+|[a-zA-Z0-9]+);", "", content)

                feed = feedparser.parse(content)
                if feed.bozo:
                    # 如果 feed 格式不正确，feed.bozo 为 true
                    logger.warning(
                        f"RSS 源 {feed_url} 格式不正确: {feed.bozo_exception}"
                    )
                successful_feeds.append(feed_url)
            except Exception as e:
                logger.warning(f"检查 RSS 源失败: {feed_url} - 错误: {e}")
                failed_feeds.append(feed_url)
        return successful_feeds, failed_feeds

    def get_new_articles(self) -> List[Dict[str, Any]]:
        """
        从所有配置的 RSS 源中获取新文章，并应用关键词过滤器。

        此方法会遍历所有 RSS 源，解析它们，提取每篇文章的关键信息，
        并通过过滤器进行筛选。它会执行两层去重：
        1. 本次运行内的去重，防止不同源的同一篇文章被重复获取。
        2. 基于短期数据库的去重，防止近期已处理过的文章被再次获取。

        Returns:
            List[Dict[str, Any]]: 一个包含新文章的列表。每个文章是一个字典，
                                  结构为: {"title": str, "link": str,
                                           "content": str, "published_date": datetime}
        """
        all_new_articles: List[Dict[str, Any]] = []
        links_in_this_run: set[str] = set()  # 用于跟踪本次运行中已遇到的链接
        # 如果已由启动检查设置，则使用会话特定的列表，
        # 否则使用配置文件中的列表。
        feeds_to_fetch = (
            self.session_rss_feeds
            if self.session_rss_feeds is not None
            else get_config_manager().get("rss_feeds", [])
        )
        logger.info(f"开始从 {len(feeds_to_fetch)} 个 RSS 源获取文章...")

        for feed_url in feeds_to_fetch:
            # 简单模仿来源为网站首页
            base_url = (
                feed_url.split("/rss")[0]
                if "/rss" in feed_url
                else feed_url.split("/feed")[0]
                if "/feed" in feed_url
                else feed_url.replace("http://", "")
                .replace("https://", "")
                .split("/")[0]
            )

            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (compatible; Feedly/1.0; "
                    "+http://www.feedly.com/fetcher.html)"
                ),  # 伪装成Feedly
                "Accept": (
                    "application/rss+xml, application/atom+xml, "
                    "application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5"
                ),
                "Referer": base_url,
                "Accept-Encoding": "gzip, deflate, br",
                "Connection": "keep-alive",
                "Cache-Control": "no-cache",  # 告诉服务器不要使用缓存，每次都给最新内容
            }
            try:
                # 使用 requests 获取原始 RSS 内容
                response = requests.get(feed_url, headers=headers, timeout=10)
                response.raise_for_status()  # 检查 HTTP 错误

                # 尝试解码内容，优先使用响应头中的编码，否则使用 utf-8
                try:
                    content = response.content.decode("utf-8")
                except UnicodeDecodeError:
                    try:
                        content = response.content.decode("gbk")
                    except UnicodeDecodeError:
                        content = response.content.decode(
                            response.encoding or "latin-1", errors="replace"
                        )

                # 预处理：替换常见的非标准 HTML 实体，例如 &nbsp; 为空格
                # 这是一种启发式方法，旨在解决特定类型的解析问题
                content = re.sub(r"&nbsp;", " ", content, flags=re.IGNORECASE)
                content = re.sub(r"&amp;", "&", content, flags=re.IGNORECASE)
                content = re.sub(r"&lt;", "<", content, flags=re.IGNORECASE)
                content = re.sub(r"&gt;", ">", content, flags=re.IGNORECASE)
                content = re.sub(r"&quot;", '"', content, flags=re.IGNORECASE)
                content = re.sub(r"&apos;", "'", content, flags=re.IGNORECASE)
                content = re.sub(r"&(#x[0-9a-fA-F]+|[a-zA-Z0-9]+);", "", content)

                # 使用 feedparser 库解析预处理后的内容
                feed = feedparser.parse(content)

                if feed.bozo:
                    logger.info(
                        f"RSS 源 {feed_url} 格式不规范 (bozo error): "
                        f"{feed.bozo_exception}"
                    )

                vaild_article = 0
                for entry in feed.entries:
                    # --- 1. 提取并清洗核心信息 ---
                    title = self._clean_html_content(entry.get("title", "N/A"))
                    link = entry.get("link", "")

                    # 如果链接为空，则跳过
                    if not link:
                        continue

                    summary = self._clean_html_content(entry.get("summary", ""))
                    content = self._clean_html_content(
                        entry.get("description", summary)
                    )

                    # --- 2. 转换发布日期 ---
                    # 如果解析失败或条目中没有日期，则默认为当前时间
                    published_date = datetime.now()
                    if hasattr(entry, "published_parsed") and entry.published_parsed:
                        # 将 feedparser 的 time.struct_time 格式转换为
                        # 标准的 datetime 对象
                        published_date = datetime.fromtimestamp(
                            mktime(entry.published_parsed)
                        )

                    # --- 3. 应用关键词过滤 ---
                    # 将标题和摘要拼接起来，用于关键词搜索，以提高匹配范围
                    full_content = f"{title} {summary} {content}"
                    if not self._article_passes_filter(full_content):
                        logger.info(f"文章不含关键词，跳过: {title}")
                        continue

                    # --- 4. 去重检查 (两阶段) ---
                    # 阶段一: 检查本次运行中是否已见过该链接
                    if link in links_in_this_run:
                        logger.debug(f"文章在本次运行中已存在，跳过: {title}")
                        continue
                    # 阶段二: 检查短期去重数据库
                    if self.deduplication_db.link_exists(link):
                        logger.debug(f"文章已存在于去重数据库中，跳过: {title}")
                        continue

                    # --- 5. 格式化并添加到结果列表 ---
                    article = {
                        "title": title,
                        "link": link,
                        "summary": summary,
                        "content": entry.get(
                            "description", summary
                        ),  # 使用 description，回退到 summary
                        "published_date": published_date,
                    }
                    vaild_article += 1
                    all_new_articles.append(article)
                    links_in_this_run.add(link)  # 将新链接添加到本次运行的集合中
                logger.debug(
                    f"源: {feed.feed.get('title', feed_url)}处理完毕, "
                    f"共获取{vaild_article}篇通过过滤的文章"
                )

            except Exception as e:
                # 如果在处理某个 RSS 源时发生任何预料之外的错误，
                # 则打印错误信息并继续处理下一个源
                logger.error(f"错误：处理 RSS 源 {feed_url} 时发生错误: {e}")
                continue

        logger.info(f"获取完成。共找到 {len(all_new_articles)} 篇通过过滤的新文章。")
        return all_new_articles
