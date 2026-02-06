"""
Scrapy runner script for easy execution with normal and fallback modes.

Usage:
    Normal mode (fresh): python run.py
    Fallback mode: python run.py --fallback
"""

import os
import sys
import argparse
import subprocess
import uuid
import logging

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Snapdeal Scrapy Scraper")
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="Run in fallback mode, retrying failed URLs from activity_log",
    )
    return parser.parse_args()


def main():
    """Main entry point for Scrapy runner."""
    args = parse_args()

    # Generate unique run ID
    run_id = str(uuid.uuid4())

    # Build scrapy command
    scrapy_cmd = ["scrapy", "crawl", "snapdeal_category"]

    # Add run_id argument (always passed)
    scrapy_cmd.extend(["-a", f"run_id={run_id}"])

    # Add fallback argument if specified
    if args.fallback:
        scrapy_cmd.extend(["-a", "fallback=true"])
        logger.info(f"Starting Scrapy in FALLBACK mode with run_id: {run_id}")
    else:
        logger.info(f"Starting Scrapy in FRESH mode with run_id: {run_id}")

    # Change to scrapy_scraper directory and run
    project_dir = os.path.join(os.path.dirname(__file__), "scrapy_scraper")

    # Execute scrapy command
    result = subprocess.run(scrapy_cmd, cwd=project_dir)

    logger.info(f"Scrapy finished with return code: {result.returncode}")
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
