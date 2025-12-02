import base64
import hashlib
import hmac
import json
import time
from typing import Any, Dict

import requests

from uncocoon.config import get_config_manager
from uncocoon.logger_config import logger


class Notifier:
    """
    负责通过飞书机器人发送通知和简报。
    """

    def __init__(self):
        """
        初始化 Notifier 实例。
        """
        config_manager = get_config_manager()
        notifier_config = config_manager.get("notifier", {})
        self.webhook_url = notifier_config.get("feishu_webhook_url")
        self.signing_secret = notifier_config.get("feishu_signing_secret")
        self.session = requests.Session()

    def _generate_sign(self, timestamp: int) -> str:
        """
        根据时间戳和密钥生成飞书机器人所需的安全签名。
        """
        string_to_sign = f"{timestamp}\n{self.signing_secret}"
        hmac_code = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
        sign = base64.b64encode(hmac_code).decode("utf-8")
        return sign

    def _format_card(self, briefing_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        将简报数据格式化为飞书消息卡片JSON。
        """
        analysis = briefing_data.get("analysis", {})
        articles = briefing_data.get("articles", [])
        usage_data = briefing_data.get("usage_data", {})
        estimated_cost = briefing_data.get("estimated_cost", 0)
        today_str = briefing_data.get("date", "")

        header = {
            "template": "blue",
            "title": {"content": f"🚀 时事简报 - {today_str}", "tag": "plain_text"},
        }

        review_element = {
            "tag": "div",
            "text": {
                "content": f"**本期时事简评**\n{analysis.get('review', 'N/A')}",
                "tag": "lark_md",
            },
        }

        focus_points_content = "**未来关注点**\n"
        focus_points = analysis.get("focus_points", [])
        if focus_points:
            for point in focus_points:
                focus_points_content += f"- **{point.get('point', '')}**: {point.get('reason', '')}\n"
        else:
            focus_points_content += "无"
        focus_element = {
            "tag": "div",
            "text": {"content": focus_points_content, "tag": "lark_md"},
        }

        article_elements = []
        if articles:
            article_elements.append({"tag": "hr"})
            article_elements.append(
                {
                    "tag": "div",
                    "text": {"content": "**新闻精选**", "tag": "lark_md"},
                }
            )
            for article in articles:
                article_text = (
                    f"[{article['title']}]({article['link']})\n<font color='grey'>摘要: {article['summary']}</font>"
                )
                article_elements.append(
                    {
                        "tag": "div",
                        "text": {"content": article_text, "tag": "lark_md"},
                    }
                )

        total_tokens = usage_data.get("prompt_tokens", 0) + usage_data.get("completion_tokens", 0)
        stat_text = f"本次消耗: {total_tokens} tokens | 预估成本: ${estimated_cost:.4f}"
        stat_element = {
            "tag": "note",
            "elements": [{"content": stat_text, "tag": "plain_text"}],
        }

        card = {
            "config": {"wide_screen_mode": True},
            "header": header,
            "elements": [
                review_element,
                focus_element,
                *article_elements,
                {"tag": "hr"},
                stat_element,
            ],
        }
        return card

    def send_briefing_card(self, briefing_data: Dict[str, Any]) -> bool:
        """
        发送结构化的简报数据到飞书。
        """
        if not self.webhook_url:
            logger.warning("飞书 Webhook URL 未配置，跳过发送。")
            return False

        card_payload = self._format_card(briefing_data)
        payload = {"msg_type": "interactive", "card": card_payload}

        # 如果配置了签名密钥，则计算并添加签名
        if self.signing_secret:
            timestamp = int(time.time())
            sign = self._generate_sign(timestamp)
            payload["timestamp"] = timestamp
            payload["sign"] = sign

        try:
            response = self.session.post(
                self.webhook_url,
                headers={"Content-Type": "application/json"},
                data=json.dumps(payload),
                timeout=10,
            )
            response.raise_for_status()
            result = response.json()
            if result.get("StatusCode") == 0 or result.get("code") == 0:
                logger.info("简报已成功发送至飞书。")
                return True
            else:
                logger.error(f"发送飞书消息失败，API响应: {result}")
                return False
        except requests.exceptions.RequestException as e:
            logger.error(f"发送飞书消息时发生网络错误: {e}")
            return False
        except Exception as e:
            logger.error(f"发送飞书消息时发生未知错误: {e}", exc_info=True)
            return False

    def send_single_article_notification(self, title: str, summary: str, link: str, importance: str) -> bool:
        """
        发送单篇重要文章的通知到飞书。
        """
        if not self.webhook_url:
            logger.warning("飞书 Webhook URL 未配置，跳过发送单篇文章通知。")
            return False

        # 构造单篇文章卡片
        card_payload = {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "red",  # 高重要性用红色
                "title": {"content": f"🚨 Breaking: {title}", "tag": "plain_text"},
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "content": f"**摘要**: {summary}\n**消息源**: [{link}]({link})",
                        "tag": "lark_md",
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "action",
                    "actions": [
                        {
                            "tag": "button",
                            "text": {"content": "阅读原文", "tag": "plain_text"},
                            "url": link,
                            "type": "primary",
                        }
                    ],
                },
            ],
        }

        payload = {"msg_type": "interactive", "card": card_payload}

        # 如果配置了签名密钥，则计算并添加签名
        if self.signing_secret:
            timestamp = int(time.time())
            sign = self._generate_sign(timestamp)
            payload["timestamp"] = timestamp
            payload["sign"] = sign

        try:
            response = self.session.post(
                self.webhook_url,
                headers={"Content-Type": "application/json"},
                data=json.dumps(payload),
                timeout=10,
            )
            response.raise_for_status()
            result = response.json()
            if result.get("StatusCode") == 0 or result.get("code") == 0:
                logger.info(f"单篇文章通知已成功发送至飞书 (标题: {title})。")
                return True
            else:
                logger.error(f"发送单篇文章通知失败，API响应: {result}")
                return False
        except requests.exceptions.RequestException as e:
            logger.error(f"发送单篇文章通知时发生网络错误: {e}")
            return False
        except Exception as e:
            logger.error(f"发送单篇文章通知时发生未知错误: {e}", exc_info=True)
            return False

    def send_alert(self, title: str, content: str) -> bool:
        """
        发送简易文本/卡片告警到飞书，用于崩溃前的快速通知。
        """
        if not self.webhook_url:
            logger.warning("飞书 Webhook URL 未配置，跳过告警发送。")
            return False

        payload = {
            "msg_type": "interactive",
            "card": {
                "config": {"wide_screen_mode": True},
                "header": {"template": "red", "title": {"content": f"⚠️ {title}", "tag": "plain_text"}},
                "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": content}}],
            },
        }

        if self.signing_secret:
            timestamp = int(time.time())
            sign = self._generate_sign(timestamp)
            payload["timestamp"] = timestamp
            payload["sign"] = sign

        try:
            response = self.session.post(
                self.webhook_url,
                headers={"Content-Type": "application/json"},
                data=json.dumps(payload),
                timeout=8,
            )
            response.raise_for_status()
            result = response.json()
            if result.get("StatusCode") == 0 or result.get("code") == 0:
                logger.info(f"已发送告警到飞书: {title}")
                return True
            logger.error(f"发送告警失败，API响应: {result}")
            return False
        except requests.exceptions.RequestException as e:
            logger.error(f"发送告警时发生网络错误: {e}")
            return False
        except Exception as e:
            logger.error(f"发送告警时发生未知错误: {e}", exc_info=True)
            return False
