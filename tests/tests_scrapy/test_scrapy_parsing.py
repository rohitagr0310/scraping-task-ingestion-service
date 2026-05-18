from scrapy.http import TextResponse, Request

from scrapy_scraper.scrapy_scraper.spiders.category_page_spider import (
    SnapdealCategorySpider,
)


def _response_from_fixture(url: str, html: str) -> TextResponse:
    """Create a Scrapy TextResponse object from fixture HTML content."""

    request = Request(url=url)
    return TextResponse(
        url=url, request=request, body=html.encode("utf-8"), encoding="utf-8"
    )


def test_scrapy_parse_product(load_fixture_html: callable) -> None:
    """Test that Scrapy spider correctly parses product page HTML."""

    spider = SnapdealCategorySpider(run_id="run-sc")
    html = load_fixture_html("product_full.html")
    response = _response_from_fixture("https://example.com/p1", html)

    items = list(spider.parse_product(response))
    assert len(items) == 1
    item = items[0]

    assert item["name"] == "Test Product Name"
    assert item["price"] == 1999.0
    assert item["discount_percent"] == 20
    assert item["rating"] == 4.5
    assert item["rating_count"] == 123
    assert item["review_count"] == 12
    assert item["image_url"].startswith("https://")
    assert item["highlights"]["Brand"] == "TestBrand"
    assert item["description"]
    assert item["is_retry"] is False


def test_scrapy_parse_product_fallback(load_fixture_html: callable) -> None:
    """Test parsing a product page in fallback mode with missing price."""

    spider = SnapdealCategorySpider(run_id="run-sc")
    html = load_fixture_html("product_missing_price.html")
    response = _response_from_fixture("https://example.com/p2", html)

    items = list(spider.parse_product_fallback(response))
    assert len(items) == 1
    item = items[0]

    assert item["price"] is None  # missing price fixture
    assert item["is_retry"] is True
