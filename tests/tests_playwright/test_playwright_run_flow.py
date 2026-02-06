from typing import Any
import pytest
from datetime import datetime
import uuid

from playwright_scrapper import pipeline as pw_pipeline
from playwright_scrapper.scraper import SnapdealScraper
from playwright_scrapper.run import run_fresh_scraper, run_fallback_scraper
from constants.db_constants import TableNames


def test_playwright_run_fresh_flow_end_to_end(
    test_db: pw_pipeline.DatabaseUtils, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test end-to-end flow of Playwright scraper in fresh mode."""

    original_db_utils = pw_pipeline.DatabaseUtils
    pw_pipeline.DatabaseUtils = lambda: test_db
    try:
        run_id = str(uuid.uuid4())
        pipeline = pw_pipeline.PlaywrightPipeline(run_id=run_id)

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

        scraper = SnapdealScraper(run_id=run_id)

        monkeypatch.setattr(
            scraper,
            "collect_product_links",
            lambda: [
                "https://example.com/p1",
                "https://example.com/p2",
            ],
        )

        def fake_extract_product_data(
            url,
        ) -> tuple[dict[str, Any], None] | tuple[None, dict[str, Any]]:
            """Fake extract_product_data method for testing."""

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
                "tool_used": "PLAYWRIGHT",
                "activity_type": "FIELD_MISSING",
                "product": {},
                "product_url": url,
            }

        monkeypatch.setattr(scraper, "extract_product_data", fake_extract_product_data)

        total_attempted, total_succeeded = run_fresh_scraper(pipeline, scraper)

        stats = pipeline.get_stats()
        assert total_attempted == 2
        assert total_succeeded == 1
        assert stats["valid_products"] == 1
        assert stats["activities_logged"] == 1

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


def test_playwright_run_fallback_flow_end_to_end(
    test_db: pw_pipeline.DatabaseUtils, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test end-to-end flow of Playwright scraper in fallback mode."""

    original_db_utils = pw_pipeline.DatabaseUtils
    pw_pipeline.DatabaseUtils = lambda: test_db
    try:
        run_id = str(uuid.uuid4())
        pipeline = pw_pipeline.PlaywrightPipeline(run_id=run_id)

        run_metadata = {
            "id": run_id,
            "tool_used": "PLAYWRIGHT",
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

        scraper = SnapdealScraper(run_id=run_id)

        pipeline.db.get_failed_products_for_retry = lambda tool_used: [
            "https://example.com/p1",
            "https://example.com/p2",
        ]

        def fake_scrape_fallback_products(
            urls,
        ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
            """Fake scrape_fallback_products method for testing."""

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
                        "tool_used": "PLAYWRIGHT",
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

        stats = pipeline.get_stats()
        assert total_attempted == 2
        assert total_succeeded == 1
        assert stats["valid_products"] == 1

        product_urls = test_db.get_all_product_urls(
            TableNames.PLAYWRIGHT_SCRAPED_PRODUCTS.value
        )
        assert len(product_urls) == 1
        assert "https://example.com/p1" in product_urls

        activity_urls = test_db.get_all_activity_urls_for_tool("PLAYWRIGHT")
        assert len(activity_urls) == 0

    finally:
        pw_pipeline.DatabaseUtils = original_db_utils
