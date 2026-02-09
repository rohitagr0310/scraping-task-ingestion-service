"""
BeautifulSoup scraper pipeline for processing and saving scraped data.
"""

import sys
import os
from typing import List, Dict

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from constants.constants import BatchSizes, ToolTypes, ActivityTypes
from database.db import DatabaseUtils
from utility.logging_utils import get_logger


class BeautifulSoupPipeline:
    """
    Pipeline that:
    - validates scraped items
    - buffers products and activities
    - performs bulk DB inserts
    """

    def __init__(self, run_id: str):
        """Initialize pipeline with database connection and buffers.

        :param run_id: UUID string of the current scraper run
        """
        self.db = DatabaseUtils()
        self.run_id = run_id
        self.logger = get_logger(__name__, run_id=str(run_id))
        self.product_buffer = []
        self.activity_buffer = []
        self.stats = {
            "products_processed": 0,  # Total products received from scraper
            "valid_products": 0,  # Products that passed validation
            "activities_logged": 0,  # Total activities (failures)
            "failed_batches": 0,  # DB insert failures
        }
        self.logger.info(f"Pipeline initialized with run_id: {run_id}")

    def get_stats(self) -> Dict:
        """Get pipeline statistics.

        :rtype: Dict
        :returns: Dictionary containing pipeline statistics.
        """

        return self.stats.copy()

    def get_existing_urls(self) -> set[str]:
        """Get all existing product URLs for this tool from database.

        This includes URLs that have been successfully scraped by this tool
        as well as URLs that appear in the activity_log for this tool (previous failures).
        Fresh runs should only target URLs that are not present in either place;
        failed URLs are handled by fallback runs.

        :rtype: set[str]
        :returns: Set of existing product URLs for this tool.
        """

        product_urls = self.db.get_product_urls_for_tool(ToolTypes.BEAUTIFULSOUP.value)
        activity_urls = self.db.get_all_activity_urls_for_tool(
            ToolTypes.BEAUTIFULSOUP.value
        )
        existing_urls = product_urls.union(activity_urls)

        self.logger.info(
            f"Found {len(product_urls)} existing products and "
            f"{len(activity_urls)} activity-log URLs for {ToolTypes.BEAUTIFULSOUP.value} "
            f"(total unique={len(existing_urls)})"
        )
        return existing_urls

    def get_failed_urls_for_retry(self) -> List[str]:
        """Get product URLs that need retrying from activity log.

        :rtype: List[str]
        :returns: List of product URLs to retry
        """
        failed_urls = self.db.get_failed_products_for_retry(
            tool_used=ToolTypes.BEAUTIFULSOUP.value
        )
        self.logger.info(f"Found {len(failed_urls)} products for retry")
        return failed_urls

    def handle_retry_failure(self, product_url: str) -> None:
        """Handle a product that failed again during retry.
        Updates retry count and potentially flags for human review.

        :param product_url: URL of the product that failed
        """
        success = self.db.update_activity_log_retry_count(
            product_url=product_url,
            tool_used=ToolTypes.BEAUTIFULSOUP.value,
            run_id=self.run_id,
        )
        if success:
            self.logger.info(f"Updated retry count for {product_url}")
        else:
            self.logger.error(f"Failed to update retry count for {product_url}")

    def handle_retry_success(self, product_url: str) -> None:
        """Handle a product that succeeded during retry.
        Removes any existing activity log entries for this product.

        :param product_url: URL of the product that succeeded
        """
        success = self.db.delete_activity_logs_for_product(
            product_url=product_url,
            tool_used=ToolTypes.BEAUTIFULSOUP.value,
        )
        if success:
            self.logger.info(f"Deleted activity logs for retried product {product_url}")
        else:
            self.logger.error(f"Failed to delete activity logs for {product_url}")

    def process_products(self, products: List[Dict], activities: List[Dict]) -> None:
        """
        Process scraped products and activities.
        Validates products and adds to appropriate buffers.

        :param products: List of scraped product dictionaries.
        :param activities: List of activity log dictionaries.
        """

        # Add existing activities from scraper to buffer
        self.activity_buffer.extend(activities)
        self.stats["activities_logged"] += len(activities)

        # Process each product received from scraper
        self.stats["products_processed"] += len(products)

        # Validate and categorize products
        for product in products:
            if all(v is None for v in product.values()):
                # All fields are None - product not found
                self.activity_buffer.append(
                    {
                        "tool_used": ToolTypes.BEAUTIFULSOUP.value,
                        "activity_type": ActivityTypes.PRODUCT_NOT_FOUND.value,
                        "product": product,
                        "product_url": product.get("url"),
                        "retry_count": 0,
                        "human_review_flag": False,
                    }
                )
                self.stats["activities_logged"] += 1  # Count failed product
            elif any(v is None for v in product.values()):
                # Some fields are None - field missing
                self.activity_buffer.append(
                    {
                        "tool_used": ToolTypes.BEAUTIFULSOUP.value,
                        "activity_type": ActivityTypes.FIELD_MISSING.value,
                        "product": product,
                        "product_url": product.get("url"),
                        "retry_count": 0,
                        "human_review_flag": False,
                    }
                )
                self.stats["activities_logged"] += 1  # Count failed product
            else:
                # Valid product
                self.product_buffer.append(product)
                self.stats["valid_products"] += 1  # Count valid product

        # Auto-flush products if buffer threshold reached
        if len(self.product_buffer) >= BatchSizes.PRODUCT_BATCH_SIZE:
            self._flush_products()

        # Auto-flush activities if buffer threshold reached
        if len(self.activity_buffer) >= BatchSizes.ACTIVITY_BATCH_SIZE:
            self._flush_activities()

    def flush_all(self) -> None:
        """Flush all buffered data to database."""

        self._flush_products()
        self._flush_activities()

    def _flush_products(self) -> None:
        """Flush product buffer to database."""

        if not self.product_buffer:
            self.logger.info("No products to flush.")
            return

        total_products = len(self.product_buffer)
        self.logger.info(f"Flushing {total_products} products to database...")

        for product in self.product_buffer:
            try:
                product_id = self.db.get_or_create_product_id(product["url"])
                is_preferred = not self.db.has_product_descriptions(product_id)
                success = self.db.insert_product_description(
                    product_id=product_id,
                    tool_used=ToolTypes.BEAUTIFULSOUP.value,
                    run_id=self.run_id,
                    product_data=product,
                    is_preferred=is_preferred,
                )
                if success:
                    self.logger.info(f"Inserted product {product['url']}")
                else:
                    self.logger.error(f"Failed to insert product {product['url']}")
                    self.stats["failed_batches"] += 1
            except Exception as e:
                self.logger.error(f"Error processing product {product.get('url')}: {e}")
                self.stats["failed_batches"] += 1

        self.product_buffer.clear()

    def _flush_activities(self) -> None:
        """Flush activity buffer to database in batches."""

        if not self.activity_buffer:
            self.logger.info("No activities to flush.")
            return

        batch_size = BatchSizes.ACTIVITY_BATCH_SIZE
        total_activities = len(self.activity_buffer)

        self.logger.info(f"Flushing {total_activities} activity logs to database...")

        for i in range(0, total_activities, batch_size):
            batch = self.activity_buffer[i : i + batch_size]
            success = self.db.bulk_insert_activity_logs(
                logs=batch,
                run_id=self.run_id,
            )
            if success:
                self.logger.info(f"Inserted batch of {len(batch)} activity logs")
            else:
                self.logger.error(
                    f"Failed to insert activity batch starting at index {i}"
                )
                self.stats["failed_batches"] += 1

        self.activity_buffer.clear()

    def close(self) -> None:
        """Close pipeline and database connection."""

        self.db.close_connection()
        self.logger.info("Pipeline closed, database connection terminated.")
