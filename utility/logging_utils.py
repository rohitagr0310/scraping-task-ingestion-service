"""
Logging utilities for the project.
"""

import logging
import os


def get_logger(
    name: str = __name__,
    log_dir: str = "logs",
    level: int = logging.INFO,
    run_id: str = None,
) -> logging.Logger:
    """
    Set up a logger with both console and file handlers

    :param name: Logger name
    :param log_dir: Directory to store log files
    :param level: Logging level
    :param run_id: Optional run ID to include in log filename

    :rtype: logging.Logger
    :return: Configured logger
    """
    # Create logs directory if it doesn't exist
    os.makedirs(log_dir, exist_ok=True)

    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Avoid duplicate handlers
    if logger.handlers:
        return logger

    # File handler
    if run_id:
        log_dir = os.path.join(log_dir, f"{run_id}")
        os.makedirs(log_dir, exist_ok=True)

    log_file_path = os.path.join(log_dir, f"{name}.log")
    file_handler = logging.FileHandler(log_file_path)
    file_handler.setLevel(level)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)

    # Formatter
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    # Add handlers
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger
