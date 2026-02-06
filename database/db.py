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

    def get_all_product_urls(self, table_name: str) -> set[str]:
        """Get all product URLs from the specified table.

        :param table_name: Name of the table to query.
        :return: Set of URLs.
        """
        if table_name not in [t.value for t in TableNames]:
            raise ValueError(f"Invalid table name: {table_name}")

        query = sql.SQL("SELECT url FROM {table}").format(
            table=sql.Identifier(table_name)
        )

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
