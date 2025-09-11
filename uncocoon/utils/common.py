"""
提供通用的辅助函数。
"""

from datetime import datetime


def get_env_info() -> str:
    """获取并格式化当前的环境信息，目前只包含日期。"""
    return f"当前时间：{datetime.now().strftime('%Y年%m月%d日')}"
