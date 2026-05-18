"""
Playwright scraper pipeline for processing and saving scraped data.
"""

import sys
import os
from typing import List, Dict

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from constants.constants import BatchSizes, ToolTypes, ActivityTypes
from database.db import DatabaseUtils
from constants.db_constants import TableNames
from utility.logging_utils import get_logger


class PlaywrightPipeline:
    """
    Pipeline that:
    - validates scraped items
    - buffers products and activities
    - performs bulk DB inserts
    """

    def __init__(self, run_id: str | None = None):
        """Initialize pipeline with database connection and buffers.

        :param run_id: UUID string of the current scraper run. Can be None
            when the pipeline is used only for read-only operations such as
            fetching existing URLs.
        """
        self.db = DatabaseUtils()
        self.run_id = run_id
        self.logger = (
            get_logger(__name__, run_id=str(run_id)) if run_id else get_logger(__name__)
        )
        self.product_buffer: List[Dict] = []
        self.activity_buffer: List[Dict] = []
        self.stats = {
            "products_processed": 0,
            "valid_products": 0,
            "activities_logged": 0,
            "failed_batches": 0,
        }
        self.logger.info("Pipeline initialized with database connection.")

    def get_stats(self) -> Dict:
        """Return a copy of the pipeline statistics."""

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

        product_urls = self.db.get_product_urls_for_tool(ToolTypes.PLAYWRIGHT.value)
        activity_urls = self.db.get_all_activity_urls_for_tool(
            ToolTypes.PLAYWRIGHT.value
        )
        existing_urls = product_urls.union(activity_urls)

        self.logger.info(
            f"Found {len(product_urls)} existing products and "
            f"{len(activity_urls)} activity-log URLs for {ToolTypes.PLAYWRIGHT.value} "
            f"(total unique={len(existing_urls)})"
        )
        return existing_urls

    def get_failed_urls_for_retry(self) -> List[str]:
        """Get product URLs that need retrying from activity log."""

        failed_urls = self.db.get_failed_products_for_retry(
            tool_used=ToolTypes.PLAYWRIGHT.value
        )
        self.logger.info(f"Found {len(failed_urls)} products for retry")
        return failed_urls

    def handle_retry_failure(self, product_url: str) -> None:
        """Update retry count for a product that failed again during retry."""

        if not self.run_id:
            self.logger.error(
                f"Cannot update retry count for {product_url} without a run_id"
            )
            return

        success = self.db.update_activity_log_retry_count(
            product_url=product_url,
            tool_used=ToolTypes.PLAYWRIGHT.value,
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
            tool_used=ToolTypes.PLAYWRIGHT.value,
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

        # Add existing activities to buffer
        self.activity_buffer.extend(activities)
        self.stats["activities_logged"] += len(activities)

        # Validate and categorize products
        self.stats["products_processed"] += len(products)

        for product in products:
            if all(v is None for v in product.values()):
                # All fields are None - product not found
                self.activity_buffer.append(
                    {
                        "tool_used": ToolTypes.PLAYWRIGHT.value,
                        "activity_type": ActivityTypes.PRODUCT_NOT_FOUND.value,
                        "product": product,
                        "product_url": product.get("url"),
                    }
                )
                self.stats["activities_logged"] += 1
            elif any(v is None for v in product.values()):
                # Some fields are None - field missing
                self.activity_buffer.append(
                    {
                        "tool_used": ToolTypes.PLAYWRIGHT.value,
                        "activity_type": ActivityTypes.FIELD_MISSING.value,
                        "product": product,
                        "product_url": product.get("url"),
                    }
                )
                self.stats["activities_logged"] += 1
            else:
                # Valid product
                self.product_buffer.append(product)
                self.stats["valid_products"] += 1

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
            if not self.run_id:
                self.logger.error("run_id is not set; cannot insert products")
                self.stats["failed_batches"] += 1
                continue
            try:
                product_id = self.db.get_or_create_product_id(product["url"])
                is_preferred = not self.db.has_product_descriptions(product_id)
                success = self.db.insert_product_description(
                    product_id=product_id,
                    tool_used=ToolTypes.PLAYWRIGHT.value,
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

            if not self.run_id:
                self.logger.error(
                    "run_id is not set; cannot insert activities with run metadata"
                )
                success = False
            else:
                success = self.db.bulk_insert_activity_logs(batch, self.run_id)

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
