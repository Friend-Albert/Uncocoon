# /Users/carpediem/project/SmartBrief/notifier.py

import smtplib
import time
import os
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Dict, Any

# Import the shared logger
from smartbrief.logger_config import logger
from smartbrief.config import config_manager

class Notifier:
    """
    负责通过邮件发送通知和简报。
    """

    def __init__(self):
        """
        初始化 Notifier 实例。
        """

    def _send_email(self, subject: str, html_content: str) -> bool:
        """
        连接到 SMTP 服务器并发送邮件。

        Args:
            subject (str): 邮件主题。
            html_content (str): 邮件内容的 HTML 格式。

        Returns:
            bool: 如果邮件发送成功，返回 True，否则返回 False。
        """
        smtp_config = config_manager.get("smtp", {})
        server_addr = smtp_config.get("server")
        use_ssl = smtp_config.get("ssl", True)
        default_port = 465 if use_ssl else 587
        port = smtp_config.get("port", default_port)
        username = smtp_config.get("username")
        password = smtp_config.get("password")
        sender_email = smtp_config.get("sender_email")
        receiver_email = smtp_config.get("receiver_email")

        if not all([server_addr, port, username, password, sender_email, receiver_email]):
            logger.error("SMTP 配置不完整，无法发送邮件。")
            return False

        # Ensure receiver_email is a list
        receivers = receiver_email if isinstance(receiver_email, list) else [receiver_email]
        if not receivers:
            logger.error("收件人列表为空，无法发送邮件。")
            return False

        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["From"] = sender_email
        message["To"] = ", ".join(receivers) # Join list into a comma-separated string

        # 创建 HTML 部分
        part = MIMEText(html_content, "html", "utf-8")
        message.attach(part)

        try:
            # 根据 SSL 配置选择不同的 SMTP 连接方式
            if use_ssl:
                # 使用 SMTP_SSL，连接已加密
                with smtplib.SMTP_SSL(server_addr, port) as server:
                    server.login(username, password)
                    server.sendmail(sender_email, receivers, message.as_string())
            else:
                # 使用标准 SMTP，然后升级到 TLS
                with smtplib.SMTP(server_addr, port) as server:
                    server.starttls()  # 启用安全传输模式
                    server.login(username, password)
                    server.sendmail(sender_email, receivers, message.as_string())
            logger.info(f"邮件已成功发送至 {len(receivers)} 个收件人，主题: {subject}")
            return True
        except Exception as e:
            logger.error(f"发送邮件时出错: {e}")
            return False

    def _save_briefing(self, content: str, file_format: str):
        """
        将简报内容保存到本地文件。
        """
        now = datetime.now()
        year = now.strftime("%Y")
        month = now.strftime("%m")
        day = now.strftime("%d")
        send_time = now.strftime("%H%M%S")
        
        file_name = f"{month}-{day}-{send_time}.{file_format}"
        
        dir_path = os.path.join("brief", year, month)
        
        try:
            os.makedirs(dir_path, exist_ok=True)
            file_path = os.path.join(dir_path, file_name)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)
            logger.info(f"简报已成功保存到文件: {file_path}")
        except Exception as e:
            logger.error(f"保存简报到文件时出错: {e}")

    def _generate_markdown_briefing(self, analysis: Dict[str, Any], articles: List[Dict[str, Any]], total_tokens: int, estimated_cost: float, today_str: str, processed_counts_str: str) -> str:
        """
        生成 Markdown 格式的简报内容。
        """
        markdown = f"# 科技财经简报 - {today_str}\n\n"
        
        markdown += "## 本期时事简评\n"
        markdown += f"{analysis.get('review', 'N/A')}\n\n"
        
        markdown += "## 未来关注点\n"
        for point in analysis.get('focus_points', []):
            markdown += f"* **{point.get('point', '')}**: {point.get('reason', '')}\n"
        markdown += "\n"
        
        markdown += "## 新闻精选\n"
        sorted_articles = sorted(articles, key=lambda x: ('High', 'Medium', 'Low').index(x.get('importance', 'Low')))
        for article in sorted_articles:
            markdown += f"### {article['title']}\n"
            markdown += f"**重要性:** {article.get('importance', 'N/A')}\n\n"
            markdown += f"**简介:** {article['summary']}\n\n"
            markdown += f"[阅读原文]({article['link']})\n\n"
        
        markdown += "---\n"
        markdown += f"{processed_counts_str}\n"
        markdown += f"本次简报生成消耗：总计 **{total_tokens}** tokens，预估花费 **${estimated_cost:.4f}**。\n"
        
        return markdown

    def send_scheduled_briefing(self, analysis: Dict[str, Any], articles: List[Dict[str, Any]], total_tokens: int, estimated_cost: float, processed_article_counts: Dict[str, int]):
        """
        格式化并发送每日的定时简报，并带有重试机制。
        成功发送后，将简报保存到本地文件。

        Args:
            analysis (Dict[str, Any]): 包含 'review' 和 'focus_points' 的宏观分析。
            articles (List[Dict[str, Any]]): 要包含在简报中的新闻列表。
            total_tokens (int): 本次简报生成消耗的总 token 数。
            estimated_cost (float): 本次简报生成的预估花费。
            processed_article_counts (Dict[str, int]): 本周期内按重要性分类的文章计数字典。
        
        Returns:
            bool: 如果邮件发送成功，返回 True，否则返回 False。
        """
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")
        subject = f"科技财经简报 - {today_str}"

        # --- 构建统计信息字符串 ---
        total_processed = sum(processed_article_counts.values())
        counts_detail = f"高: {processed_article_counts.get('高', 0)}, 中: {processed_article_counts.get('中', 0)}, 低: {processed_article_counts.get('低', 0)}, 不重要: {processed_article_counts.get('不重要', 0)}"
        processed_counts_str = f"本周期内共分析了 **{total_processed}** 篇文章 ({counts_detail})。"
        processed_counts_html_str = f"本周期内共分析了 <b>{total_processed}</b> 篇文章 ({counts_detail})。"

        # --- 构建 HTML 内容 ---
        html = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; color: #333; }}
                h1, h2 {{ color: #1a73e8; }}
                .review, .focus, .news-section {{ margin-bottom: 30px; }}
                .article {{ border-left: 3px solid #ddd; padding-left: 15px; margin-bottom: 15px; }}
                .high {{ border-left-color: #d93025; }}
                .medium {{ border-left-color: #f29900; }}
                .low {{ border-left-color: #1e8e3e; }}
                a {{ color: #1a73e8; text-decoration: none; }}
                a:hover {{ text-decoration: underline; }}
                .cost-info {{ font-size: 0.9em; color: #666; margin-top: 20px; border-top: 1px solid #eee; padding-top: 10px; }}
            </style>
        </head>
        <body>
            <h1>科技财经简报 - {today_str}</h1>
            
            <div class="review">
                <h2>本期时事简评</h2>
                <p>{analysis.get('review', 'N/A')}</p>
            </div>

            <div class="focus">
                <h2>未来关注点</h2>
                <ul>
        """
        for point in analysis.get('focus_points', []):
            html += f"<li><b>{point.get('point', '')}</b>: {point.get('reason', '')}</li>"
        html += """
                </ul>
            </div>

            <div class="news-section">
                <h2>新闻精选</h2>
        """
        # 按重要性排序
        sorted_articles = sorted(articles, key=lambda x: ('High', 'Medium', 'Low').index(x.get('importance', 'Low')))
        for article in sorted_articles:
            importance_class = article.get('importance', 'low').lower()
            html += f"""
                <div class="article {importance_class}">
                    <h3>{article['title']}</h3>
                    <p><b>简介:</b> {article['summary']}</p>
                    <p><a href=\"{article['link']}\">阅读原文</a></p>
                </div>
            """
        html += f"""
            </div>
            <div class="cost-info">
                <p>{processed_counts_html_str}</p>
                <p>本次简报生成消耗：总计 <b>{total_tokens}</b> tokens，预估花费 <b>${estimated_cost:.4f}</b>。</p>
            </div>
        </body>
        </html>
        """

        # --- 生成 Markdown 内容 ---
        markdown = self._generate_markdown_briefing(analysis, articles, total_tokens, estimated_cost, today_str, processed_counts_str)

        max_retries = 3
        for attempt in range(max_retries):
            if self._send_email(subject, html):
                self._save_briefing(markdown, "md")
                return True
            if attempt < max_retries - 1:
                # 使用指数退避策略
                wait_time = 2 ** attempt
                logger.warning(f"邮件发送失败，将在 {wait_time} 秒后重试... (第 {attempt + 2}/{max_retries} 次尝试)")
                time.sleep(wait_time)
        
        logger.error(f"邮件发送失败，已达到最大重试次数 ({max_retries})。")
        return False
