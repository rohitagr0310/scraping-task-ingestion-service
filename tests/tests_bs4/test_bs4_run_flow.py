from typing import Any
import pytest
from datetime import datetime
import uuid

from beautifulsoup_scraper import pipeline as bs4_pipeline
from beautifulsoup_scraper.scraper import BeautifulSoupScraper
from beautifulsoup_scraper.run import run_fresh_scraper, run_fallback_scraper
from constants.db_constants import TableNames


def test_bs4_run_fresh_flow_end_to_end(
    test_db: bs4_pipeline.DatabaseUtils, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Test end-to-end flow of BeautifulSoup scraper in fresh mode,
    including data insertion into the test database.
    """

    # Patch pipeline to use real test DB
    original_db_utils = bs4_pipeline.DatabaseUtils
    bs4_pipeline.DatabaseUtils = lambda: test_db
    try:
        run_id = str(uuid.uuid4())
        pipeline = bs4_pipeline.BeautifulSoupPipeline(run_id=run_id)

        # Insert run metadata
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

        scraper = BeautifulSoupScraper(run_id=run_id)

        # Simulate small category and discovery of two new URLs
        monkeypatch.setattr(scraper, "get_total_products", lambda: 3)
        monkeypatch.setattr(
            scraper,
            "scrape_all_products",
            lambda total, existing, target: [
                "https://example.com/p1",
                "https://example.com/p2",
            ],
        )

        # One valid product, one missing field -> activity
        def fake_scrape_product_page(
            url,
        ) -> tuple[dict[str, Any], None] | tuple[None, dict[str, Any]]:
            """Fake scrape_product_page method for testing."""

            if url.endswith("p1"):
                return (
                    {
                        "url": url,
                        "name": "P1",
                        "price": 100.0,
                        "discount_percent": 10,
                        "rating": 4.0,
                        "rating_count": 10,
                        "review_count": 2,
                        "image_url": "https://example.com/i.jpg",
                        "highlights": {"Brand": "B"},
                        "description": "D",
                    },
                    None,
                )
            return None, {
                "tool_used": "BEAUTIFULSOUP",
                "activity_type": "FIELD_MISSING",
                "product": {},
                "product_url": url,
            }

        monkeypatch.setattr(scraper, "scrape_product_page", fake_scrape_product_page)

        total_attempted, total_succeeded = run_fresh_scraper(pipeline, scraper)

        # Stats
        stats = pipeline.get_stats()
        assert total_attempted == 2
        assert total_succeeded == 1
        assert stats["valid_products"] == 1
        assert stats["activities_logged"] == 1

        # Query real DB to verify data insertion
        product_urls = test_db.get_all_product_urls(
            TableNames.BS4_SCRAPED_PRODUCTS.value
        )
        assert len(product_urls) == 1
        assert "https://example.com/p1" in product_urls

        activity_urls = test_db.get_all_activity_urls_for_tool("BEAUTIFULSOUP")
        assert len(activity_urls) == 1
        assert "https://example.com/p2" in activity_urls

    finally:
        bs4_pipeline.DatabaseUtils = original_db_utils


def test_bs4_run_fallback_flow_end_to_end(
    test_db: bs4_pipeline.DatabaseUtils, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test end-to-end flow of BeautifulSoup scraper in fallback mode."""

    # Patch pipeline to use real test DB
    original_db_utils = bs4_pipeline.DatabaseUtils
    bs4_pipeline.DatabaseUtils = lambda: test_db
    try:
        run_id = str(uuid.uuid4())
        pipeline = bs4_pipeline.BeautifulSoupPipeline(run_id=run_id)

        # Insert run metadata
        run_metadata = {
            "id": run_id,
            "tool_used": "BEAUTIFULSOUP",
            "run_type": "fallback",
            "started_at": datetime.now(),
            "completed_at": None,
            "total_attempted": 0,
            "total_succeeded": 0,
            "total_failed": 0,
            "execution_time_seconds": None,
            "items_per_minute": None,
        }
        test_db.insert_scraper_run_metadata(run_metadata)

        scraper = BeautifulSoupScraper(run_id=run_id)

        # Pipeline should retry exactly these URLs
        # Monkeypatch DB method on the fake instance via pipeline.db
        pipeline.db.get_failed_products_for_retry = lambda tool_used: [
            "https://example.com/p1",
            "https://example.com/p2",
        ]

        # Scraper returns one success, one failure
        def fake_scrape_fallback_products(urls):
            return (
                [
                    {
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
                ],
                [
                    {
                        "tool_used": "BEAUTIFULSOUP",
                        "activity_type": "FIELD_MISSING",
                        "product": {},
                        "product_url": "https://example.com/p2",
                    }
                ],
            )

        monkeypatch.setattr(
            scraper, "scrape_fallback_products", fake_scrape_fallback_products
        )

        total_attempted, total_succeeded = run_fallback_scraper(pipeline, scraper)

        # Stats
        stats = pipeline.get_stats()
        assert total_attempted == 2
        assert total_succeeded == 1
        assert stats["valid_products"] == 1

        # Fallback success should delete activity logs for p1
        # Fallback failure should update retry count for p2
        # Fallback should NOT insert new activity logs

        # Query real DB to verify
        product_urls = test_db.get_all_product_urls(
            TableNames.BS4_SCRAPED_PRODUCTS.value
        )
        assert len(product_urls) == 1
        assert "https://example.com/p1" in product_urls

        activity_urls = test_db.get_all_activity_urls_for_tool("BEAUTIFULSOUP")
        assert len(activity_urls) == 0

    finally:
        bs4_pipeline.DatabaseUtils = original_db_utils
