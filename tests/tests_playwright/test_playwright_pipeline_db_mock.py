import pytest
from constants.db_constants import TableNames
from datetime import datetime
import uuid

from database.db import DatabaseUtils


def test_playwright_pipeline_flush_end_to_end(
    test_db: DatabaseUtils, monkeypatch: pytest.MonkeyPatch
) -> None:
    from playwright_scrapper import pipeline as pw_pipeline

    """End-to-end test for PlaywrightPipeline to verify that products and activities
    are correctly flushed to the database.
    """

    # Patch to use real test DB
    original_db_utils = pw_pipeline.DatabaseUtils
    pw_pipeline.DatabaseUtils = lambda: test_db
    try:
        run_id = str(uuid.uuid4())
        pipeline = pw_pipeline.PlaywrightPipeline(run_id=run_id)

        # Insert run metadata
        run_metadata = {
            "id": run_id,
            "tool_used": "PLAYWRIGHT",
            "run_type": "fresh",
            "started_at": datetime.now(),
            "completed_at": None,
            "total_attempted": 0,
            "total_succeeded": 0,
            "total_failed": 0,
            "execution_time_seconds": None,
            "items_per_minute": None,
        }
        test_db.insert_scraper_run_metadata(run_metadata)

        valid_product = {
            "url": "https://example.com/p1",
            "name": "P1",
            "price": 100.0,
            "discount_percent": 10,
            "rating": 4.0,
            "rating_count": 10,
            "review_count": 2,
            "image_url": "https://example.com/i.jpg",
            "highlights": {"Brand": "B"},
            "description": "D",
        }
        missing_product = {
            **valid_product,
            "url": "https://example.com/p2",
            "price": None,
        }

        pipeline.process_products([valid_product, missing_product], [])
        pipeline.flush_all()

        # Query real DB to verify
        product_urls = test_db.get_all_product_urls(
            TableNames.PLAYWRIGHT_SCRAPED_PRODUCTS.value
        )
        assert len(product_urls) == 1
        assert "https://example.com/p1" in product_urls

        activity_urls = test_db.get_all_activity_urls_for_tool("PLAYWRIGHT")
        assert len(activity_urls) == 1
        assert "https://example.com/p2" in activity_urls

    finally:
        pw_pipeline.DatabaseUtils = original_db_utils
