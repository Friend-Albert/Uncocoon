# uncocoon/logger_config.py
import datetime
import functools
import json
import logging
import os
import sys
from logging import handlers

import structlog
from structlog.types import WrappedLogger

# --- 自定义处理器 (v4 - “独立流水线”版) ---


def add_local_timestamp(_, __, event_dict: dict) -> dict:
    """添加一个 YYYY-MM-DD HH:MM:SS 格式的本地时间戳。"""
    now = datetime.datetime.now()
    event_dict["timestamp"] = now.strftime("%Y-%m-%d %H:%M:%S")
    return event_dict


def format_callsite_and_cleanup_for_console(_, __, event_dict: dict) -> dict:
    """为控制台精确排版，并清理所有不需要的临时字段。"""
    # 1. 精确排版
    log_event = event_dict.get("event", "")
    filename = event_dict.get("filename", "")
    lineno = event_dict.get("lineno", 0)
    callsite = f"[{filename}:{lineno}]" if filename and lineno else ""

    # 关键修正：将代码位置放在消息前面，并进行对齐
    event_dict["event"] = f"{callsite:<25} {log_event}"

    # 2. 清理所有临时或内部字段
    event_dict.pop("filename", None)
    event_dict.pop("func_name", None)
    event_dict.pop("lineno", None)
    event_dict.pop("pathname", None)
    event_dict.pop("stack_info", None)
    event_dict.pop("exception", None)
    event_dict.pop("_record", None)
    event_dict.pop("_from_structlog", None)

    return event_dict


def setup_logger() -> WrappedLogger:
    """设置一个集中的、基于structlog的结构化日志记录器。"""

    # --- 步骤1: 定义独立的处理器流水线 ---

    # a) 文件日志流水线 (目标: 结构化数据完整性)
    json_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.CallsiteParameterAdder(
            {
                structlog.processors.CallsiteParameter.FILENAME,
                structlog.processors.CallsiteParameter.LINENO,
                structlog.processors.CallsiteParameter.FUNC_NAME,
            }
        ),
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        add_local_timestamp,  # 使用新的、精确格式的时间戳
        structlog.processors.JSONRenderer(
            serializer=functools.partial(json.dumps, ensure_ascii=False)
        ),
    ]

    # b) 控制台日志流水线 (目标: 人类阅读舒适性)
    console_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.CallsiteParameterAdder(
            {
                structlog.processors.CallsiteParameter.FILENAME,
                structlog.processors.CallsiteParameter.LINENO,
            }
        ),
        structlog.stdlib.PositionalArgumentsFormatter(),
        add_local_timestamp,  # 使用新的、精确格式的时间戳
        format_callsite_and_cleanup_for_console,  # 使用新的、用于精确排版的处理器
        structlog.dev.ConsoleRenderer(colors=True),
    ]

    # --- 步骤2: 配置structlog ---
    structlog.configure(
        processors=[structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # --- 步骤3: 定义并应用针对不同环境的格式化器 ---
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "uncocoon.log")

    # a) 文件处理器
    file_handler = handlers.RotatingFileHandler(
        log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_formatter = structlog.stdlib.ProcessorFormatter(processors=json_processors)
    file_handler.setFormatter(file_formatter)

    # b) 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_formatter = structlog.stdlib.ProcessorFormatter(
        processors=console_processors
    )
    console_handler.setFormatter(console_formatter)

    # --- 步骤4: 将配置好的处理器添加到根日志记录器 ---
    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)
    root_logger.setLevel(logging.INFO)

    return structlog.get_logger("uncocoon")


# 导入此模块时创建并配置日志记录器实例
logger: WrappedLogger = setup_logger()
