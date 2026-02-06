"""Playwright scraper entry point with run metadata and fallback support."""

import os
import sys
import argparse
import uuid
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from playwright_scrapper.pipeline import PlaywrightPipeline
from playwright_scrapper.scraper import SnapdealScraper
from database.db import DatabaseUtils
from constants.constants import MAX_PRODUCTS_PER_RUN, HEADLESS, RunTypes, ToolTypes
from utility.logging_utils import get_logger
from utility.time_utils import time_operation


run_id = uuid.uuid4()
logger = get_logger(__name__, run_id=str(run_id))


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="Retry failed products instead of fresh scraping",
    )
    return parser.parse_args()


def create_run_metadata(run_id: uuid.UUID, run_type: str):
    return {
        "id": str(run_id),
        "tool_used": ToolTypes.PLAYWRIGHT.value,
        "run_type": run_type,
        "started_at": datetime.now(),
        "completed_at": None,
        "total_attempted": 0,
        "total_succeeded": 0,
        "total_failed": 0,
        "execution_time_seconds": None,
        "items_per_minute": None,
    }


def run_fresh_scraper(pipeline: PlaywrightPipeline, scraper: SnapdealScraper):
    """Run fresh scraping mode for Playwright (existing logic preserved)."""

    playwright = browser = context = page = None
    try:
        playwright, browser, context, page = scraper.setup_browser()

        product_links = scraper.collect_product_links()

        product_count = 0
        for idx, product_url in enumerate(
            list(product_links)[:MAX_PRODUCTS_PER_RUN], 1
        ):
            logger.info(
                f"Scraping product {idx}/{min(len(product_links), MAX_PRODUCTS_PER_RUN)}: {product_url}"
            )
            product, activity = scraper.extract_product_data(product_url)

            if product:
                pipeline.process_products([product], [])
            if activity:
                pipeline.process_products([], [activity])

            product_count += 1

        pipeline.flush_all()
        logger.info(f"Scraped {product_count} products successfully")

        stats = pipeline.get_stats()
        total_succeeded = stats["valid_products"]
        total_failed = stats["activities_logged"]
        total_attempted = total_succeeded + total_failed
        return total_attempted, total_succeeded

    finally:
        scraper.close()


def run_fallback_scraper(pipeline: PlaywrightPipeline, scraper: SnapdealScraper):
    """Run fallback mode - retry failed products from activity log."""

    failed_urls = pipeline.get_failed_urls_for_retry()
    if not failed_urls:
        logger.info("No failed products to retry")
        return 0, 0

    logger.info(f"Found {len(failed_urls)} failed products to retry")

    playwright = browser = context = page = None
    try:
        playwright, browser, context, page = scraper.setup_browser()

        products, activities = scraper.scrape_fallback_products(failed_urls)

        for product in products:
            pipeline.handle_retry_success(product["url"])
            pipeline.process_products([product], [])

        for activity in activities:
            pipeline.handle_retry_failure(activity["product_url"])

        pipeline.flush_all()

        stats = pipeline.get_stats()
        total_succeeded = stats["valid_products"]
        total_failed = len(activities)  # Number of retries that failed again
        total_attempted = len(products) + len(activities)  # Total URLs attempted
        return total_attempted, total_succeeded

    finally:
        scraper.close()


def main():
    args = parse_args()

    run_type = RunTypes.FALLBACK.value if args.fallback else RunTypes.FRESH.value
    logger.info(f"Starting {run_type} run with ID: {run_id}")

    run_metadata = create_run_metadata(run_id, run_type)
    db = DatabaseUtils()
    success = db.insert_scraper_run_metadata(run_metadata)
    if not success:
        logger.error("Failed to insert run metadata")
        return

    logger.info(f"Run metadata inserted for run_id: {run_id}")

    pipeline = None
    total_attempted = 0
    total_succeeded = 0

    try:
        with time_operation(
            "Playwright Scraping Operation", run_id=str(run_id)
        ) as timer:
            pipeline = PlaywrightPipeline(run_id=str(run_id))
            scraper = SnapdealScraper(headless=HEADLESS, max_count=MAX_PRODUCTS_PER_RUN)

            if args.fallback:
                logger.info("Running in fallback mode to retry failed products")
                total_attempted, total_succeeded = run_fallback_scraper(
                    pipeline, scraper
                )
            else:
                logger.info("Running in fresh scraping mode")
                total_attempted, total_succeeded = run_fresh_scraper(pipeline, scraper)

            stats = pipeline.get_stats()
            logger.info(f"Pipeline stats: {stats}")
            logger.info("Scraping and processing completed successfully")

        execution_time_seconds = timer.duration_ms / 1000 if timer.duration_ms else None

    except Exception as e:
        logger.error(f"Scraper failed: {e}")
        execution_time_seconds = None

    finally:
        success = db.update_scraper_run_metadata(
            str(run_id), total_attempted, total_succeeded, execution_time_seconds
        )

        if success:
            logger.info(
                f"Run metadata updated: {total_attempted} attempted, "
                f"{total_succeeded} succeeded, "
                f"execution_time: {execution_time_seconds}s"
            )
        else:
            logger.error("Failed to update run metadata")

        if pipeline:
            pipeline.close()
        db.close_connection()
        logger.info("Playwright scraper run finished.")


if __name__ == "__main__":
    main()
