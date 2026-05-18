# Define your item pipelines here
#
# Don't forget to add your pipeline to the ITEM_PIPELINES setting
# See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html


import logging
import sys
import os
from datetime import datetime

# Ensure the parent directory is in sys.path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from constants.db_constants import TableNames
from constants.constants import ActivityTypes, ToolTypes, BatchSizes, RunTypes
from database.db import DatabaseUtils
from typing import Dict, List


class ScrapyScraperPipeline:
    """
    Scrapy pipeline that:
    - buffers scraped items
    - performs bulk DB inserts
    - tracks run metadata and statistics
    - handles retry logic for fallback mode
    """

    def open_spider(self, spider):
        """
        Called once when spider starts.
        """
        self.logger = logging.getLogger(__name__)
        self.db = DatabaseUtils()

        # Get run_id from spider
        self.run_id = getattr(spider, "run_id", "unknown")
        self.is_fallback_mode = getattr(spider, "is_fallback_mode", False)

        self.logger.info(
            f"Pipeline opened with run_id: {self.run_id}, fallback_mode: {self.is_fallback_mode}"
        )

        self.product_buffer: List[Dict] = []
        self.activity_buffer: List[Dict] = []

        # Stats tracking
        self.stats = {
            "products_processed": 0,  # Total products received from scraper
            "valid_products": 0,  # Products that passed validation
            "activities_logged": 0,  # Total activities (failures)
            "failed_batches": 0,  # DB insert failures
        }

        # Track start time for execution time calculation
        self.start_time = datetime.now()

        # Create initial run metadata
        run_metadata = self._create_run_metadata()
        success = self.db.insert_scraper_run_metadata(run_metadata)

        if success:
            self.logger.info(f"Run metadata inserted for run_id: {self.run_id}")
        else:
            self.logger.error(
                f"Failed to insert run metadata for run_id: {self.run_id}"
            )

        self.logger.info("Spider opened, database connection initialized.")

    def _create_run_metadata(self) -> Dict:
        """Create initial run metadata dictionary.

        :return: Dictionary with initial run metadata
        """
        run_type = (
            RunTypes.FALLBACK.value if self.is_fallback_mode else RunTypes.FRESH.value
        )

        return {
            "id": self.run_id,
            "tool_used": ToolTypes.SCRAPY.value,
            "run_type": run_type,
            "started_at": datetime.now(),
            "completed_at": None,
            "total_attempted": 0,
            "total_succeeded": 0,
            "total_failed": 0,
            "execution_time_seconds": None,
            "items_per_minute": None,
        }

    def process_item(self, item, spider):
        """
        Called for every scraped item.
        """
        product_data = dict(item)
        is_retry = product_data.pop("is_retry", False)

        self.stats["products_processed"] += 1

        # Check if any data point is null (field missing)
        if any(value is None for value in product_data.values()):
            # Log as field missing
            activity = {
                "tool_used": ToolTypes.SCRAPY.value,
                "activity_type": ActivityTypes.FIELD_MISSING.value,
                "product": dict(product_data),
                "product_url": product_data.get("url"),
                "retry_count": 0,
                "human_review_flag": False,
            }
            self.activity_buffer.append(activity)
            self.stats["activities_logged"] += 1

            # If this was a retry that failed again, update retry count
            if is_retry:
                self._handle_retry_failure(product_data.get("url"))

        # all fields are null
        elif all(value is None for value in product_data.values()):
            # Log as complete failure
            activity = {
                "tool_used": ToolTypes.SCRAPY.value,
                "activity_type": ActivityTypes.PRODUCT_NOT_FOUND.value,
                "product": {},
                "product_url": product_data.get("url"),
                "retry_count": 0,
                "human_review_flag": False,
            }
            self.activity_buffer.append(activity)
            self.stats["activities_logged"] += 1

            # If this was a retry that failed again, update retry count
            if is_retry:
                self._handle_retry_failure(product_data.get("url"))
        else:
            # Valid product
            self.product_buffer.append(product_data)
            self.stats["valid_products"] += 1

            # If this was a successful retry, remove old activity log entries
            if is_retry:
                self._handle_retry_success(product_data.get("url"))

        if len(self.product_buffer) >= BatchSizes.PRODUCT_BATCH_SIZE:
            self._flush_products()

        if len(self.activity_buffer) >= BatchSizes.ACTIVITY_BATCH_SIZE:
            self._flush_activity_logs()

        return item

    def close_spider(self, spider):
        """
        Called once when spider closes.
        Flush remaining buffers and update run metadata.
        """

        self._flush_products()
        self._flush_activity_logs()

        # Update run metadata with final stats
        total_succeeded = self.stats["valid_products"]
        total_failed = self.stats["activities_logged"]
        total_attempted = total_succeeded + total_failed

        # Calculate execution time manually
        end_time = datetime.now()
        elapsed_time = (end_time - self.start_time).total_seconds()

        success = self.db.update_scraper_run_metadata(
            self.run_id,
            total_attempted,
            total_succeeded,
            elapsed_time,
        )

        if success:
            self.logger.info(
                f"Run metadata updated: {total_attempted} attempted, "
                f"{total_succeeded} succeeded, "
                f"execution_time: {elapsed_time}s"
            )
        else:
            self.logger.error("Failed to update run metadata")

        self.db.close_connection()
        self.logger.info(
            f"Spider closed, final buffers flushed and database connection closed. "
            f"Stats: {self.stats}"
        )

    def _handle_retry_success(self, product_url: str) -> None:
        """Handle a product that succeeded during retry.
        Removes any existing activity log entries for this product.

        :param product_url: URL of the product that succeeded
        """
        success = self.db.delete_activity_logs_for_product(
            product_url=product_url,
            tool_used=ToolTypes.SCRAPY.value,
        )
        if success:
            self.logger.info(f"Deleted activity logs for retried product {product_url}")
        else:
            self.logger.error(f"Failed to delete activity logs for {product_url}")

    def _handle_retry_failure(self, product_url: str) -> None:
        """Handle a product that failed again during retry.
        Updates retry count and potentially flags for human review.

        :param product_url: URL of the product that failed
        """
        success = self.db.update_activity_log_retry_count(
            product_url=product_url,
            tool_used=ToolTypes.SCRAPY.value,
            run_id=self.run_id,
        )
        if success:
            self.logger.info(f"Updated retry count for {product_url}")
        else:
            self.logger.error(f"Failed to update retry count for {product_url}")

    def _flush_products(self):
        """
        Flush product buffer to DB.
        """

        if not self.product_buffer:
            return

        self.logger.info(f"Flushing {len(self.product_buffer)} products to database.")
        for product in self.product_buffer:
            try:
                product_id = self.db.get_or_create_product_id(product["url"])
                is_preferred = not self.db.has_product_descriptions(product_id)
                success = self.db.insert_product_description(
                    product_id=product_id,
                    tool_used=ToolTypes.SCRAPY.value,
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

    def _flush_activity_logs(self):
        """
        Flush activity log buffer to DB.
        """

        if not self.activity_buffer:
            return

        self.logger.info(
            f"Flushing {len(self.activity_buffer)} activity logs to database."
        )
        success = self.db.bulk_insert_activity_logs(
            logs=self.activity_buffer,
            run_id=self.run_id,
        )
        if success:
            self.logger.info(
                f"Successfully inserted {len(self.activity_buffer)} activity logs."
            )
        else:
            self.logger.error(
                f"Failed to insert {len(self.activity_buffer)} activity logs."
            )
            self.stats["failed_batches"] += 1
        self.activity_buffer.clear()
