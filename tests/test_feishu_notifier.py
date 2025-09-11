from datetime import datetime
from unittest.mock import MagicMock, patch

from uncocoon.logger_config import logger
from uncocoon.services.notifier import Notifier


def create_sample_briefing_data():
    """创建一份用于测试的、结构化的简报数据。"""
    today_str = datetime.now().strftime("%Y-%m-%d")

    sample_data = {
        "analysis": {
            "review": "这是一个测试简评。AI领域依旧是市场关注的焦点，大模型和硬件的竞争日趋激烈。",
            "focus_points": [
                {"point": "多模态能力", "reason": "各大厂商都在积极布局，预计将成为下一个竞争热点。"},
                {"point": "AI Agent", "reason": "应用场景逐渐清晰，有望带来新的商业模式。"},
            ],
        },
        "articles": [
            {
                "title": "[测试文章] OpenAI 发布了新一代模型",
                "summary": "新模型在逻辑推理和代码生成方面有显著提升。",
                "link": "https://www.example.com/article1",
            },
            {
                "title": "[测试文章] 谷歌展示了其最新的AI硬件",
                "summary": "新的TPU芯片在能效比上取得了重大突破。",
                "link": "https://www.example.com/article2",
            },
        ],
        "usage_data": {"prompt_tokens": 15000, "completion_tokens": 3000},
        "estimated_cost": 0.0850,
        "date": today_str,
    }
    return sample_data


def create_sample_single_article_data():
    """创建一份用于测试的、高重要性单篇文章数据。"""
    return {
        "title": "[高重要性测试] 某公司在AI芯片领域取得突破",
        "summary": "该公司发布了一款颠覆性AI芯片，性能远超现有产品，引发市场震动。",
        "link": "https://www.example.com/high_importance_article",
        "importance": "高",
    }


# 使用 patch 装饰器来模拟 requests.Session.post 方法
@patch("uncocoon.services.notifier.requests.Session.post")
def run_mocked_tests(mock_post):
    """在一个模拟的环境中运行所有测试。"""
    logger.info("--- [开始] 测试飞书通知发送功能 (模拟模式) ---")

    # --- 配置模拟对象 --- #
    # 创建一个模拟的响应对象
    mock_response = MagicMock()
    # 飞书成功时返回的JSON通常包含一个为0的状态码
    mock_response.json.return_value = {"StatusCode": 0, "msg": "success"}
    # 让模拟的 post 方法返回这个模拟响应
    mock_post.return_value = mock_response

    # 1. 初始化 Notifier
    try:
        # 即使配置为空，由于网络请求被模拟，初始化也不会失败
        notifier = Notifier()
        # 我们可以手动设置一个假的URL，以通过 `if not self.webhook_url:` 的检查
        notifier.webhook_url = "https://fake-webhook.com/test"
    except Exception as e:
        logger.error(f"初始化 Notifier 失败: {e}", exc_info=True)
        return

    # --- 测试简报卡片发送 --- #
    logger.info("\n--- 测试简报卡片发送 ---")
    briefing_data = create_sample_briefing_data()
    logger.info(f"已生成测试简报数据: {briefing_data}")
    logger.info("正在尝试发送飞书消息卡片 (将被模拟器拦截)...")
    success_briefing = notifier.send_briefing_card(briefing_data)

    if success_briefing:
        logger.info("简报卡片测试消息已成功发送！(模拟)")
    else:
        logger.error("简报卡片测试消息发送失败。(模拟)")
    # 断言：检查模拟的post方法是否至少被调用了一次
    mock_post.assert_called()
    logger.info("断言通过：网络发送函数已被调用。")

    # --- 测试单篇文章通知发送 --- #
    logger.info("\n--- 测试单篇文章通知发送 ---")
    single_article_data = create_sample_single_article_data()
    logger.info(f"已生成测试单篇文章数据: {single_article_data}")
    logger.info("正在尝试发送单篇文章通知 (将被模拟器拦截)...")
    success_single_article = notifier.send_single_article_notification(
        title=single_article_data["title"],
        summary=single_article_data["summary"],
        link=single_article_data["link"],
        importance=single_article_data["importance"],
    )

    if success_single_article:
        logger.info("单篇文章通知测试消息已成功发送！(模拟)")
    else:
        logger.error("单篇文章通知测试消息发送失败。(模拟)")
    # 我们可以检查调用次数是否增加
    assert mock_post.call_count == 2, f"预期调用2次，实际调用{mock_post.call_count}次"
    logger.info("断言通过：网络发送函数总共被调用了2次。")

    logger.info("\n--- [结束] 测试飞书通知发送功能 (模拟模式) ---")


if __name__ == "__main__":
    run_mocked_tests()
