"""
Time utilities for timing operations.
"""

import time
from contextlib import contextmanager
from typing import Generator
from .logging_utils import get_logger


class Timer:
    duration_ms: float

    def __init__(self):
        self.duration_ms = None


@contextmanager
def time_operation(operation_name: str, run_id: str) -> Generator[Timer, None, None]:
    """
    Context manager to time an operation.

    :param operation_name: Name of the operation for logging.
    :param run_id: Run ID for logging context.

    :yields: Timer object with duration_ms attribute
    """

    logger = get_logger(__name__, run_id=run_id)

    timer = Timer()
    start_time = time.time()
    try:
        yield timer
    finally:
        end_time = time.time()
        duration_ms = (end_time - start_time) * 1000
        timer.duration_ms = duration_ms
        logger.info(f"{operation_name} completed in {duration_ms / 1000:.2f} seconds")


def wait(seconds: float) -> None:
    """
    Pause execution for a specified number of seconds.

    :param seconds: Number of seconds to wait.
    """
    logger = get_logger(__name__)

    logger.info(f"Waiting for {seconds} seconds")
    time.sleep(seconds)
