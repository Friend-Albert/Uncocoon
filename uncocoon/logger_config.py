# uncocoon/logger_config.py
import logging
import os
import sys
from logging import handlers

import structlog
from structlog.types import WrappedLogger


def setup_logger() -> WrappedLogger:
    """
    为应用程序设置一个集中的、基于structlog的结构化日志记录器。

    本次重构的核心目标：
    1.  引入结构化日志：将日志从纯文本升级为JSON格式，使其机器可读，
        为未来的监控、查询和分析奠定基础。
    2.  区分开发与生产环境：
        -   在开发环境（控制台），输出对人眼友好的、带颜色的日志，方便调试。
        -   在生产环境（文件），输出标准的JSON格式日志，便于程序化处理。
    3.  统一日志出口：通过配置，让Python内置的logging模块和structlog无缝协作，
        所有日志（包括第三方库的日志）都能被structlog捕获并统一格式化。
    """
    # --- 步骤1: 定义共享的处理器链 (Processors) ---
    # 处理器是structlog的精髓，它们像一个流水线，一步步地处理和丰富日志条目。
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]

    # --- 步骤2: 配置Python内置的logging模块 ---
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)

    # --- 步骤3: 配置structlog ---
    structlog.configure(
        processors=shared_processors
        + [
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # --- 步骤4: 定义并应用针对不同环境的格式化器 (Formatter) ---
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "uncocoon.log")

    # 此处使用 `handlers` 而非 `logging.handlers`，因为它已在文件顶部被单独导入。
    file_handler = handlers.RotatingFileHandler(
        log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    json_formatter = structlog.stdlib.ProcessorFormatter(
        processor=structlog.processors.JSONRenderer(),
        foreign_pre_chain=shared_processors,
    )
    file_handler.setFormatter(json_formatter)

    console_handler = logging.StreamHandler(sys.stdout)
    console_formatter = structlog.stdlib.ProcessorFormatter(
        processor=structlog.dev.ConsoleRenderer(colors=True),
        foreign_pre_chain=shared_processors,
    )
    console_handler.setFormatter(console_formatter)

    # --- 步骤5: 将配置好的处理器添加到根日志记录器 ---
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)
    root_logger.setLevel(logging.INFO)

    return structlog.get_logger("uncocoon")


# 导入此模块时创建并配置日志记录器实例
logger: WrappedLogger = setup_logger()
