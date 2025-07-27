# uncocoon/logger_config.py
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from logging import handlers


# --- 自定义Formatter，用于显示北京时间 ---
class BeijingTimeFormatter(logging.Formatter):
    """一个自定义的 Formatter，用于将日志时间显示为北京时间 (UTC+8)。"""

    def formatTime(self, record, datefmt=None):
        # 定义北京时区
        beijing_tz = timezone(timedelta(hours=8))
        # 将日志记录的创建时间（通常是UTC时间戳）转换为北京时间
        ct = datetime.fromtimestamp(record.created, tz=beijing_tz)

        if datefmt:
            s = ct.strftime(datefmt)
        else:
            # 默认使用 ISO 8601 格式，并包含毫秒
            s = ct.strftime("%Y-%m-%d %H:%M:%S")
        return s


def setup_logger() -> logging.Logger:
    """
    设置一个简单的、基于标准库logging的日志记录器。
    日志格式: 北京时间 - 日志等级 - [文件名:行号] - 日志内容
    """
    # 1. 获取名为 "uncocoon" 的 logger 实例
    logger = logging.getLogger("uncocoon")
    logger.setLevel(logging.INFO)

    # 3. 防止因重复调用此函数而导致 handler 被重复添加
    if logger.hasHandlers():
        logger.handlers.clear()

    # 4. 定义日志格式
    # 北京时间由自定义的 BeijingTimeFormatter 处理，这里只需定义结构
    log_format = "%(asctime)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s"
    formatter = BeijingTimeFormatter(log_format)

    # 5. 配置控制台处理器 (StreamHandler)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    # 6. 配置文件处理器 (RotatingFileHandler)
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "uncocoon.log")

    file_handler = handlers.RotatingFileHandler(
        log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    # 7. 将配置好的处理器添加到 logger
    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger


# 在模块导入时，直接创建并配置好 logger 实例，供其他模块使用
logger: logging.Logger = setup_logger()
