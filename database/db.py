"""
PostgreSQL database helper class.
Provides connection handling and bulk insert operations
to be reused across all scraping tools.
"""

import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_batch, Json
from typing import Dict, List

from constants.db_constants import TableNames
from config.environment_config import EnvironmentConfig


class DatabaseUtils:
    """Stateless PostgreSQL executor for bulk inserts."""

    def __init__(self):
        """Initialize database connection."""

        self.conn = psycopg2.connect(
            host=EnvironmentConfig.DB_HOST,
            port=EnvironmentConfig.DB_PORT,
            dbname=EnvironmentConfig.DB_NAME,
            user=EnvironmentConfig.DB_USER,
            password=EnvironmentConfig.DB_PASSWORD,
        )

    def close_connection(self) -> None:
        """Close database connection."""

        if self.conn:
            self.conn.close()

    def bulk_insert_products(
        self,
        table_name: str,
        products: List[Dict],
        run_id: str,
    ) -> bool:
        """Bulk insert products into the specified table.

        :params: table_name (str): Name of the target table.
        :params: products (List[Dict]): List of product dictionaries.
        :params: run_id (str): UUID string of the scraper run.

        :rtype: bool
        :returns: True if insert was successful, False otherwise.
        """

        if not products:
            return False

        if table_name not in [t.value for t in TableNames]:
            raise ValueError(f"Invalid table name: {table_name}")

        for product in products:
            if "highlights" in product and product["highlights"] is not None:
                product["highlights"] = Json(product["highlights"])

        query = sql.SQL("""
            INSERT INTO {table} (
                url, name, price, discount_percent,
                rating, rating_count, review_count,
                image_url, highlights, description, run_id
            )
            VALUES (
                %(url)s, %(name)s, %(price)s, %(discount_percent)s,
                %(rating)s, %(rating_count)s, %(review_count)s,
                %(image_url)s, %(highlights)s, %(description)s, %(run_id)s
            )
        """).format(table=sql.Identifier(table_name))

        for product in products:
            product["run_id"] = run_id

        try:
            cursor = self.conn.cursor()
            execute_batch(cursor, query, products)
            self.conn.commit()
            return True

        except Exception:
            self.conn.rollback()
            return False

    def bulk_insert_activity_logs(
        self,
        logs: List[Dict],
        run_id: str,
    ) -> bool:
        """Bulk insert activity logs into the activity_log table.

        :params: logs (List[Dict]): List of activity log dictionaries.
        :params: run_id (str): UUID string of the scraper run.

        :rtype: bool
        :returns: True if insert was successful, False otherwise.
        """

        if not logs:
            return False

        for log in logs:
            log["product"] = Json(log.get("product"))
            log["retry_count"] = log.get("retry_count", 0)
            log["human_review_flag"] = log.get("human_review_flag", False)
            log["run_id"] = run_id

        query = """
            INSERT INTO activity_log (
                tool_used, activity_type, product,
                product_url, retry_count, human_review_flag, run_id
            )
            VALUES (
                %(tool_used)s, %(activity_type)s, %(product)s,
                %(product_url)s, %(retry_count)s, %(human_review_flag)s, %(run_id)s
            )
        """

        try:
            cursor = self.conn.cursor()
            execute_batch(cursor, query, logs)
            self.conn.commit()
            return True

        except Exception:
            self.conn.rollback()
            return False

    def get_all_product_urls(self) -> set[str]:
        """Get all product URLs from the products table.

        :return: Set of URLs.
        """
        query = "SELECT url FROM products"

        try:
            cursor = self.conn.cursor()
            cursor.execute(query)
            urls = {row[0] for row in cursor.fetchall()}
            return urls
        except Exception:
            return set()

    def get_all_activity_urls_for_tool(self, tool_used: str) -> set[str]:
        """Get all product URLs for a given tool from the activity_log table.

        This is used to avoid re-scraping URLs that have already failed in previous
        runs. Fresh runs should only target URLs that are neither successfully
        scraped (product tables) nor present in the activity log for that tool.

        :param tool_used: Tool identifier (e.g., 'BEAUTIFULSOUP').
        :return: Set of URLs.
        """

        query = """
            SELECT DISTINCT product_url
            FROM activity_log
            WHERE tool_used = %s
        """

        try:
            cursor = self.conn.cursor()
            cursor.execute(query, (tool_used,))
            urls = {row[0] for row in cursor.fetchall()}
            return urls
        except Exception:
            return set()

    def get_failed_products_for_retry(
        self,
        tool_used: str,
    ) -> List[str]:
        """Get product URLs that failed but haven't reached max retries.

        :params: tool_used (str): Tool to get failed products for.

        :rtype: List[str]
        :returns: List of product URLs to retry.
        """

        query = """
            SELECT DISTINCT product_url
            FROM activity_log
            WHERE tool_used = %s
            AND human_review_flag = false
            AND retry_count < 3
        """

        try:
            cursor = self.conn.cursor()
            cursor.execute(query, (tool_used,))
            urls = [row[0] for row in cursor.fetchall()]
            return urls

        except Exception:
            return []

    def update_activity_log_retry_count(
        self,
        product_url: str,
        tool_used: str,
        run_id: str,
    ) -> bool:
        """Update the retry count of an activity log entry.

        :params: product_url (str): URL of the product.
        :params: tool_used (str): Tool that attempted the scrape.
        :params: run_id (str): UUID string of current run.

        :rtype: bool
        :returns: True if update was successful, False otherwise.
        """

        update_query = """
            UPDATE activity_log
            SET retry_count = retry_count + 1,
                human_review_flag = CASE
                    WHEN retry_count + 1 >= 3 THEN TRUE
                    ELSE human_review_flag
                END,
                run_id = %s
            WHERE product_url = %s AND tool_used = %s
        """

        try:
            cursor = self.conn.cursor()
            cursor.execute(update_query, (run_id, product_url, tool_used))
            self.conn.commit()
            return True

        except Exception:
            self.conn.rollback()
            return False

    def insert_scraper_run_metadata(
        self,
        run_metadata: Dict,
    ) -> bool:
        """Insert scraper run metadata into the scraper_runs_metadata table.

        :params: run_metadata (Dict): Dictionary containing run metadata.

        :rtype: bool
        :returns: True if insert was successful, False otherwise.
        """

        query = """
            INSERT INTO scraper_runs_metadata (
                id, tool_used, run_type,
                started_at, completed_at,
                total_attempted, total_succeeded,
                total_failed, execution_time_seconds, items_per_minute
            )
            VALUES (
                %(id)s, %(tool_used)s, %(run_type)s,
                %(started_at)s, %(completed_at)s,
                %(total_attempted)s, %(total_succeeded)s,
                %(total_failed)s, %(execution_time_seconds)s, %(items_per_minute)s
            )
        """

        try:
            cursor = self.conn.cursor()
            cursor.execute(query, run_metadata)
            self.conn.commit()
            return True

        except Exception:
            self.conn.rollback()
            return False

    def update_scraper_run_metadata(
        self,
        run_id: str,
        total_attempted: int,
        total_succeeded: int,
        execution_time_seconds: float = None,
    ) -> bool:
        """Update the metadata of a scraper run metadata entry.

        :params: run_id (str): UUID string of the scraper run.
        :params: total_attempted (int): Total number of attempted scrapes.
        :params: total_succeeded (int): Total number of successful scrapes.
        :params: execution_time_seconds (float): Total execution time in seconds.

        :rtype: bool
        :returns: True if update was successful, False otherwise.
        """

        # Calculate items_per_minute in Python
        items_per_minute = None
        if execution_time_seconds and execution_time_seconds > 0:
            items_per_minute = (total_succeeded / execution_time_seconds) * 60
        else:
            items_per_minute = 0.0

        update_query = """
            UPDATE scraper_runs_metadata
            SET completed_at = NOW(),
                total_attempted = %s,
                total_succeeded = %s,
                total_failed = %s,
                execution_time_seconds = %s,
                items_per_minute = %s
            WHERE id = %s
        """

        try:
            cursor = self.conn.cursor()
            cursor.execute(
                update_query,
                (
                    total_attempted,
                    total_succeeded,
                    total_attempted - total_succeeded,
                    execution_time_seconds,
                    items_per_minute,
                    run_id,
                ),
            )
            self.conn.commit()
            return True

        except Exception:
            self.conn.rollback()
            return False

    def delete_activity_logs_for_product(
        self,
        product_url: str,
        tool_used: str,
    ) -> bool:
        """Delete activity log entries for a given product URL and tool.

        :params: product_url (str): URL of the product.
        :params: tool_used (str): Tool that attempted the scrape.

        :rtype: bool
        :returns: True if deletion was successful, False otherwise.
        """

        delete_query = """
            DELETE FROM activity_log
            WHERE product_url = %s AND tool_used = %s
        """

        try:
            cursor = self.conn.cursor()
            cursor.execute(delete_query, (product_url, tool_used))
            self.conn.commit()
            return True

        except Exception:
            self.conn.rollback()
            return False

    def get_or_create_product_id(self, url: str) -> str:
        """Get the product_id for a URL, or create a new product if it doesn't exist.

        :param url: Product URL.
        :return: UUID string of the product_id.
        """
        query = """
            INSERT INTO products (url)
            VALUES (%s)
            ON CONFLICT (url) DO NOTHING
            RETURNING id
        """
        try:
            cursor = self.conn.cursor()
            cursor.execute(query, (url,))
            result = cursor.fetchone()
            if result:
                product_id = str(result[0])
            else:
                # If no RETURNING, fetch existing
                cursor.execute("SELECT id FROM products WHERE url = %s", (url,))
                product_id = str(cursor.fetchone()[0])
            self.conn.commit()
            return product_id
        except Exception:
            self.conn.rollback()
            raise

    def insert_product_description(
        self,
        product_id: str,
        tool_used: str,
        run_id: str,
        product_data: Dict,
        is_preferred: bool,
    ) -> bool:
        """Insert or update a product description.

        :param product_id: UUID of the product.
        :param tool_used: Tool that scraped it.
        :param run_id: UUID of the run.
        :param product_data: Dict with product fields.
        :param is_preferred: Whether this is the preferred description.
        :return: True if successful.
        """
        # Check if description exists
        check_query = """
            SELECT id FROM product_descriptions
            WHERE product_id = %s AND tool_used = %s
        """
        cursor = self.conn.cursor()
        cursor.execute(check_query, (product_id, tool_used))
        exists = cursor.fetchone()

        if exists:
            # Update
            update_query = """
                UPDATE product_descriptions
                SET name = %s, price = %s, discount_percent = %s,
                    rating = %s, rating_count = %s, review_count = %s,
                    image_url = %s, highlights = %s, description = %s,
                    is_preferred = %s, scraped_at = NOW(), run_id = %s
                WHERE product_id = %s AND tool_used = %s
            """
            try:
                cursor.execute(
                    update_query,
                    (
                        product_data.get("name"),
                        product_data.get("price"),
                        product_data.get("discount_percent"),
                        product_data.get("rating"),
                        product_data.get("rating_count"),
                        product_data.get("review_count"),
                        product_data.get("image_url"),
                        Json(product_data.get("highlights")),
                        product_data.get("description"),
                        is_preferred,
                        run_id,
                        product_id,
                        tool_used,
                    ),
                )
                self.conn.commit()
                return True
            except Exception:
                self.conn.rollback()
                return False
        else:
            # Insert
            insert_query = """
                INSERT INTO product_descriptions (
                    product_id, tool_used, run_id, name, price, discount_percent,
                    rating, rating_count, review_count, image_url, highlights,
                    description, is_preferred
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            try:
                cursor.execute(
                    insert_query,
                    (
                        product_id,
                        tool_used,
                        run_id,
                        product_data.get("name"),
                        product_data.get("price"),
                        product_data.get("discount_percent"),
                        product_data.get("rating"),
                        product_data.get("rating_count"),
                        product_data.get("review_count"),
                        product_data.get("image_url"),
                        Json(product_data.get("highlights")),
                        product_data.get("description"),
                        is_preferred,
                    ),
                )
                self.conn.commit()
                return True
            except Exception:
                self.conn.rollback()
                return False

    def set_preferred_for_product(self, product_id: str, tool_used: str) -> bool:
        """Set is_preferred=True for the given tool and False for others.

        :param product_id: UUID of the product.
        :param tool_used: Tool to prefer.
        :return: True if successful.
        """
        try:
            cursor = self.conn.cursor()
            # First, set all to False
            cursor.execute(
                "UPDATE product_descriptions SET is_preferred = FALSE WHERE product_id = %s",
                (product_id,),
            )
            # Then set the preferred one
            cursor.execute(
                "UPDATE product_descriptions SET is_preferred = TRUE WHERE product_id = %s AND tool_used = %s",
                (product_id, tool_used),
            )
            self.conn.commit()
            return True
        except Exception:
            self.conn.rollback()
            return False

    def has_product_descriptions(self, product_id: str) -> bool:
        """Check if a product has any descriptions.

        :param product_id: UUID of the product.
        :return: True if has descriptions.
        """
        query = "SELECT 1 FROM product_descriptions WHERE product_id = %s LIMIT 1"
        try:
            cursor = self.conn.cursor()
            cursor.execute(query, (product_id,))
            return cursor.fetchone() is not None
        except Exception:
            return False
