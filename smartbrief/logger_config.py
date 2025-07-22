# /Users/carpediem/project/SmartBrief/logger_config.py

import logging
import os
import sys
from logging.handlers import RotatingFileHandler


def setup_logger():
    """
    为应用程序设置一个集中的日志记录器。
    """
    # 获取根日志记录器
    logger = logging.getLogger("SmartBrief")
    logger.setLevel(logging.INFO)  # 设置要处理的最低消息级别

    # 定义日志目录和文件
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs")
    os.makedirs(log_dir, exist_ok=True)  # 如果日志目录不存在，则创建它
    log_file = os.path.join(log_dir, "smartbrief.log")

    # 创建一个格式化程序
    formatter = logging.Formatter(
        "[%(asctime)s] - %(levelname)s - %(filename)s:%(lineno)d - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 创建一个将日志消息写入控制台（标准输出）的处理程序
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    # 创建一个将日志消息写入文件并进行轮换的处理程序
    # 每个文件最大10MB，最多保留5个备份文件
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
    )
    file_handler.setFormatter(formatter)

    # 将处理程序添加到日志记录器
    # 此检查可防止在再次调用该函数时多次添加处理程序
    if not logger.handlers:
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)

    return logger


# 导入此模块时创建并配置日志记录器实例
logger = setup_logger()
