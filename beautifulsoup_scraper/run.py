"""
Run script for BeautifulSoup scraper.
Orchestrates the scraping pipeline.
"""

import sys
import os
import argparse
import uuid
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from beautifulsoup_scraper.scraper import BeautifulSoupScraper
from beautifulsoup_scraper.pipeline import BeautifulSoupPipeline
from database.db import DatabaseUtils
from utility.logging_utils import get_logger
from utility.time_utils import time_operation
from constants.constants import MAX_PRODUCTS_PER_RUN, RunTypes, ToolTypes


# Generate unique run ID
run_id = uuid.uuid4()

logger = get_logger(__name__, run_id=str(run_id))


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="Retry failed products instead of fresh scraping",
    )
    return parser.parse_args()


def create_run_metadata(run_id: uuid.UUID, run_type: str):
    """Create initial run metadata dictionary.

    :param run_id: UUID for this run
    :param run_type: 'fresh' or 'fallback'
    :return: Dictionary with initial run metadata
    """
    return {
        "id": str(run_id),  # Convert UUID to string for psycopg2
        "tool_used": ToolTypes.BEAUTIFULSOUP.value,
        "run_type": run_type,
        "started_at": datetime.now(),
        "completed_at": None,
        "total_attempted": 0,
        "total_succeeded": 0,
        "total_failed": 0,
        "execution_time_seconds": None,
        "items_per_minute": None,
    }


def run_fresh_scraper(pipeline: BeautifulSoupPipeline, scraper: BeautifulSoupScraper):
    """Run fresh scraping mode - scrape new products from category page.

    :param pipeline: Pipeline instance
    :param scraper: Scraper instance

    :return: Tuple of (total_attempted, total_succeeded)
    """
    # Get existing URLs from pipeline
    existing_urls = pipeline.get_existing_urls()

    # Get total products in the category from the website
    total_products = scraper.get_total_products()
    if not total_products:
        logger.error("Failed to get total product count")
        return 0, 0

    # We want up to MAX_PRODUCTS_PER_RUN *NEW* products, but we must
    # respect the website's real total so that the last page uses the
    # correct remainder size (e.g. 800, 6 for 806 products).
    target_new = min(total_products, MAX_PRODUCTS_PER_RUN)
    logger.info(
        f"Total products reported by site: {total_products}. Targeting {target_new} NEW products"
    )

    # Phase 1: discover NEW product URLs only
    logger.info("Starting discovery phase (listing pages)...")
    new_urls = scraper.scrape_all_products(total_products, existing_urls, target_new)
    logger.info(f"Discovery complete: {len(new_urls)} new product URLs")

    if not new_urls:
        logger.info("No new product URLs discovered to scrape")
        return 0, 0

    # Phase 2: scrape product pages one by one and stream into pipeline
    logger.info("Starting product detail scraping phase...")
    for idx, url in enumerate(new_urls, 1):
        logger.info(f"Scraping product {idx}/{len(new_urls)}: {url}")
        product, activity = scraper.scrape_product_page(url)

        if product:
            pipeline.process_products([product], [])
        if activity:
            pipeline.process_products([], [activity])

    # Flush any remaining products/activities in buffer
    pipeline.flush_all()

    # Get accurate stats from pipeline (after validation)
    stats = pipeline.get_stats()
    total_succeeded = stats["valid_products"]  # Only valid products
    total_failed = stats["activities_logged"]  # Failed products
    total_attempted = total_succeeded + total_failed

    return total_attempted, total_succeeded


def run_fallback_scraper(
    pipeline: BeautifulSoupPipeline, scraper: BeautifulSoupScraper
):
    """Run fallback mode - retry failed products from activity log.

    :param pipeline: Pipeline instance
    :param scraper: Scraper instance
    :return: Tuple of (total_attempted, total_succeeded)
    """
    # Get failed URLs that need retry
    failed_urls = pipeline.get_failed_urls_for_retry()

    if not failed_urls:
        logger.info("No failed products to retry")
        return 0, 0

    logger.info(f"Found {len(failed_urls)} failed products to retry")

    # Scrape failed products
    logger.info("Starting fallback scraping phase...")
    products, activities = scraper.scrape_fallback_products(failed_urls)
    logger.info(
        f"Fallback scraping complete: {len(products)} succeeded, {len(activities)} failed again"
    )

    # Process successful retries
    for product in products:
        pipeline.handle_retry_success(product["url"])
        pipeline.process_products([product], [])

    # Process failures - update retry count (do NOT insert new activity logs)
    for activity in activities:
        pipeline.handle_retry_failure(activity["product_url"])

    # Flush all buffers
    pipeline.flush_all()

    # Get accurate stats from pipeline (after validation)
    stats = pipeline.get_stats()
    total_succeeded = stats["valid_products"]  # Only valid products
    total_attempted = len(products) + len(activities)  # Total URLs attempted

    return total_attempted, total_succeeded


def main():
    """Main entry point for BeautifulSoup scraper."""
    args = parse_args()

    # Determine run type
    run_type = RunTypes.FALLBACK.value if args.fallback else RunTypes.FRESH.value

    logger.info(f"Starting {run_type} run with ID: {run_id}")

    # Create initial run metadata
    run_metadata = create_run_metadata(run_id, run_type)

    # Insert initial run metadata to database
    db = DatabaseUtils()
    success = db.insert_scraper_run_metadata(run_metadata)
    if not success:
        logger.error("Failed to insert run metadata")
        return

    logger.info(f"Run metadata inserted for run_id: {run_id}")

    # Initialize variables that will be used after scraping
    pipeline = None
    total_attempted = 0
    total_succeeded = 0

    try:
        with time_operation(
            "BeautifulSoup Scraping operation", run_id=str(run_id)
        ) as timer:
            # Initialize pipeline with run_id (convert to string)
            pipeline = BeautifulSoupPipeline(run_id=str(run_id))
            scraper = BeautifulSoupScraper(run_id=str(run_id))

            # Execute appropriate mode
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

        # After context manager exits, timer.duration_ms is now set
        execution_time_seconds = timer.duration_ms / 1000 if timer.duration_ms else None

    except Exception as e:
        logger.error(f"Scraper failed: {e}")
        execution_time_seconds = None

    finally:
        # Update run metadata with final stats
        success = db.update_scraper_run_metadata(
            str(run_id),
            total_attempted,
            total_succeeded,
            execution_time_seconds,
        )

        if success:
            logger.info(
                f"Run metadata updated: {total_attempted} attempted, "
                f"{total_succeeded} succeeded, "
                f"execution_time: {execution_time_seconds}s"
            )
        else:
            logger.error("Failed to update run metadata")

        # Cleanup
        if pipeline:
            pipeline.close()
        db.close_connection()
        logger.info("BeautifulSoup scraper run finished.")


if __name__ == "__main__":
    main()
