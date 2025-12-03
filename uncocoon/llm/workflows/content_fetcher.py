# /Users/carpediem/project/Uncocoon/uncocoon/llm_services/content_fetcher.py
import random
from urllib.parse import urlparse

import requests
import trafilatura

from uncocoon.logger_config import logger
from uncocoon.metrics import metrics


class ContentFetcher:
    """
    一个专门负责从URL获取和提取文章正文内容的服务。
    """

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    # 针对常见站点可定制额外头/引用
    DOMAIN_HEADERS = {
        "36kr.com": {
            "Referer": "https://36kr.com/",
        },
    }

    # 简单的随机 UA 池，避免单一 UA 被快速拦截
    UA_POOL = [
        DEFAULT_HEADERS["User-Agent"],
        (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    ]

    def _build_headers(self, domain: str) -> dict:
        headers = dict(self.DEFAULT_HEADERS)
        headers["User-Agent"] = random.choice(self.UA_POOL)
        if domain in self.DOMAIN_HEADERS:
            headers.update(self.DOMAIN_HEADERS[domain])
        return headers

    def _decode_response(self, response: requests.Response) -> str:
        """
        尝试多种编码解码响应，优先使用 headers/apparent_encoding，避免中文乱码。
        """
        raw = response.content or b""
        candidates = []
        if response.encoding:
            candidates.append(response.encoding)
        if response.apparent_encoding:
            candidates.append(response.apparent_encoding)
        candidates.extend(["utf-8", "gb18030"])
        seen = set()
        for enc in candidates:
            enc_lower = enc.lower()
            if enc_lower in seen:
                continue
            seen.add(enc_lower)
            try:
                return raw.decode(enc, errors="ignore")
            except Exception:
                continue
        # 回退 requests 的默认推断
        response.encoding = response.apparent_encoding or response.encoding
        return response.text

    def fetch_article_content(self, url: str, summary: str = "", max_length: int = 32000) -> str:
        """
        获取并提取给定 URL 的文章正文。

        这个方法封装了网络请求、HTML解析和错误处理的逻辑。

        Args:
            url (str): 要获取内容的文章URL。
            max_length (int): 返回内容的最大长度，用于截断。

        Returns:
            str: 提取并截断后的文章正文。如果过程中发生任何错误，
                 会记录日志并返回一个空字符串。
        """
        try:
            domain = urlparse(url).netloc
            headers = self._build_headers(domain)
            # 使用 requests 获取页面，设置超时和伪装的 User-Agent
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()  # 如果请求失败(如 404, 500), 则抛出异常

            # 关键修复：尽量使用合适的编码解码 HTML，避免中文乱码
            html_content = self._decode_response(response)

            # 使用 trafilatura 提取正文，不包括评论和表格
            text = trafilatura.extract(html_content, include_comments=False, include_tables=False)

            # 检查空返回，并记录警告
            if not text:
                logger.warning(
                    f"trafilatura 提取内容为空 (URL: {url}, status={response.status_code}, "
                    f"html_len={len(html_content) if html_content else 0})"
                )
                # 兜底方案: 使用 trafilatura.fetch_url 再试一次
                try:
                    fallback_html = trafilatura.fetch_url(url, no_ssl=True)
                    if fallback_html:
                        fallback_text = trafilatura.extract(fallback_html, include_comments=False, include_tables=False)
                        if fallback_text:
                            logger.info(f"trafilatura.fetch_url 兜底提取成功 (URL: {url})")
                            return fallback_text[:max_length]
                        logger.warning(f"兜底 trafilatura.fetch_url 仍为空 (URL: {url}, html_len={len(fallback_html)})")
                    else:
                        logger.warning(f"兜底 trafilatura.fetch_url 未返回 HTML (URL: {url})")
                except Exception as e:  # 防止兜底影响主流程
                    logger.warning(f"兜底 trafilatura.fetch_url 过程异常 (URL: {url}): {e}")
                # 若允许，回退使用摘要，避免中断
                if summary:
                    logger.warning("正文为空，使用摘要回退: %s", url)
                    metrics.record_degradation("fetcher.summary_fallback")
                    return summary[:max_length]
                return ""

            # 截断到最大长度并返回
            return text[:max_length]

        except requests.exceptions.RequestException as e:
            logger.error(f"请求文章失败 (URL: {url}): {e}")
            return ""
        except Exception as e:
            logger.error(f"使用 trafilatura 提取文章正文时发生未知错误 (URL: {url}): {e}")
            if summary:
                logger.warning("正文提取异常，使用摘要回退: %s", url)
                metrics.record_degradation("fetcher.summary_fallback")
                return summary[:max_length]
            return ""
