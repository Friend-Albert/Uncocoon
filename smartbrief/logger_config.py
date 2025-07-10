# /Users/carpediem/project/SmartBrief/logger_config.py

import logging
import sys
import os
from logging.handlers import RotatingFileHandler

def setup_logger():
    """
    Sets up a centralized logger for the application.
    """
    # Get the root logger
    logger = logging.getLogger("SmartBrief")
    logger.setLevel(logging.INFO) # Set the minimum level of messages to handle

    # Define log directory and file
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs')
    os.makedirs(log_dir, exist_ok=True) # Create logs directory if it doesn't exist
    log_file = os.path.join(log_dir, 'smartbrief.log')

    # Create a formatter
    formatter = logging.Formatter(
        '[%(asctime)s] - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Create a handler to write log messages to the console (stdout)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    # Create a handler to write log messages to a file with rotation
    # Max 10 MB per file, keep up to 5 backup files
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024, # 10 MB
        backupCount=5
    )
    file_handler.setFormatter(formatter)

    # Add handlers to the logger
    # This check prevents adding handlers multiple times if the function is called again
    if not logger.handlers:
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)

    return logger

# Create and configure the logger instance when this module is imported
logger = setup_logger()
