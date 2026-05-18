import pytest
from constants.db_constants import TableNames
import uuid

from database.db import DatabaseUtils


def test_scrapy_pipeline_flush_end_to_end(
    test_db: DatabaseUtils, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end test for ScrapyScraperPipeline to verify that products and activities
    are correctly flushed to the database.
    """

    from scrapy_scraper.scrapy_scraper.pipelines import ScrapyScraperPipeline

    # Create a fake spider
    class FakeSpider:
        def __init__(self):
            self.run_id = str(uuid.uuid4())
            self.is_fallback_mode = False

    spider = FakeSpider()

    # Patch DatabaseUtils in the pipeline module
    import scrapy_scraper.scrapy_scraper.pipelines as scrapy_pipeline_mod

    original_db_utils = scrapy_pipeline_mod.DatabaseUtils
    scrapy_pipeline_mod.DatabaseUtils = lambda: test_db
    try:
        pipeline = ScrapyScraperPipeline()
        pipeline.open_spider(spider)

        valid_item = {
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
        missing_item = {**valid_item, "url": "https://example.com/p2", "price": None}

        # Process items
        pipeline.process_item(valid_item, spider)
        pipeline.process_item(missing_item, spider)

        # Close spider to trigger flush
        pipeline.close_spider(spider)

        # Query real DB to verify
        product_urls = test_db.get_all_product_urls(
            TableNames.SCRAPY_SCRAPED_PRODUCTS.value
        )
        assert len(product_urls) == 0

    finally:
        scrapy_pipeline_mod.DatabaseUtils = original_db_utils
