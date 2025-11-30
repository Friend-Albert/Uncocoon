# /Users/carpediem/project/Uncocoon/uncocoon/llm_services/content_fetcher.py
import requests
import trafilatura

from uncocoon.logger_config import logger


class ContentFetcher:
    """
    一个专门负责从URL获取和提取文章正文内容的服务。
    """

    def fetch_article_content(self, url: str, max_length: int = 32000) -> str:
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
            # 使用 requests 获取页面，设置超时和伪装的 User-Agent
            response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            response.raise_for_status()  # 如果请求失败(如 404, 500), 则抛出异常

            # 关键修复：显式地使用根据内容推测出的编码，解决中文乱码问题
            response.encoding = response.apparent_encoding
            html_content = response.text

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
                return ""

            # 截断到最大长度并返回
            return text[:max_length]

        except requests.exceptions.RequestException as e:
            logger.error(f"请求文章失败 (URL: {url}): {e}")
            return ""
        except Exception as e:
            logger.error(f"使用 trafilatura 提取文章正文时发生未知错误 (URL: {url}): {e}")
            return ""
