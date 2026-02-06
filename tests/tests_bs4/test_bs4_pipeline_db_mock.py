import pytest
from datetime import datetime
import uuid
from beautifulsoup_scraper import pipeline as bs4_pipeline


def test_pipeline_flushes_products_and_activities_end_to_end(
    test_db: bs4_pipeline.DatabaseUtils, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end test for BeautifulSoupPipeline to verify that products and activities
    are correctly flushed to the database.
    """

    # Patch BeautifulSoupPipeline to use the real test DB

    from beautifulsoup_scraper import pipeline as bs4_pipeline
    from constants.db_constants import TableNames

    # Temporarily replace DatabaseUtils with our test DB instance
    original_db_utils = bs4_pipeline.DatabaseUtils
    bs4_pipeline.DatabaseUtils = lambda: test_db
    try:
        run_id = str(uuid.uuid4())
        pipeline = bs4_pipeline.BeautifulSoupPipeline(run_id=run_id)

        # Insert run metadata first
        run_metadata = {
            "id": run_id,
            "tool_used": "BEAUTIFULSOUP",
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

        # Prepare one valid product and one with missing price (None)
        valid_product = {
            "url": "https://example.com/p1",
            "name": "Product",
            "price": 100.0,
            "discount_percent": 10,
            "rating": 4.0,
            "rating_count": 50,
            "review_count": 5,
            "image_url": "https://example.com/img.jpg",
            "highlights": {"Brand": "TestBrand"},
            "description": "Desc",
        }
        missing_price_product = {
            **valid_product,
            "url": "https://example.com/p2",
            "price": None,
        }

        pipeline.process_products(
            products=[valid_product, missing_price_product], activities=[]
        )
        pipeline.flush_all()

        # Query the real test DB to assert data was inserted
        # Check products table
        product_urls = test_db.get_all_product_urls(
            TableNames.BS4_SCRAPED_PRODUCTS.value
        )
        assert len(product_urls) == 1
        assert "https://example.com/p1" in product_urls

        # Check activity log
        activity_urls = test_db.get_all_activity_urls_for_tool("BEAUTIFULSOUP")
        assert len(activity_urls) == 1
        assert "https://example.com/p2" in activity_urls

    finally:
        # Restore original
        bs4_pipeline.DatabaseUtils = original_db_utils
