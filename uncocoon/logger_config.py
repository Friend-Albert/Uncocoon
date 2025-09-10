# uncocoon/logger_config.py
import logging
import sys


def setup_logger() -> logging.Logger:
    """
    设置一个简单的、基于标准库logging的日志记录器。
    在 systemd 环境下，日志只输出到标准输出流，由 journald 统一管理。
    日志格式: 日志等级 - [文件名:行号] - 日志内容
    """
    # 1. 获取名为 "uncocoon" 的 logger 实例
    logger = logging.getLogger("uncocoon")
    logger.setLevel(logging.INFO)

    # 2. 防止因重复调用此函数而导致 handler 被重复添加
    if logger.hasHandlers():
        logger.handlers.clear()

    # 3. 定义日志格式
    log_format = "%(levelname)s - [%(filename)s:%(lineno)d] - %(message)s"
    formatter = logging.Formatter(log_format)

    # 4. 配置控制台处理器 (StreamHandler)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    # 5. 将唯一的处理器添加到 logger
    logger.addHandler(console_handler)

    # 6. 为第三方库设置更高的日志级别，以避免过多的噪音
    logging.getLogger("httpx").setLevel(logging.WARNING)

    return logger


# 在模块导入时，直接创建并配置好 logger 实例，供其他模块使用
logger: logging.Logger = setup_logger()
