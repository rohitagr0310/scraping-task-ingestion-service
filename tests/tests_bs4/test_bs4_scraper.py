import pytest

from beautifulsoup_scraper import pipeline as bs4_pipeline
from beautifulsoup_scraper.scraper import BeautifulSoupScraper


def test_parse_full_fields_bs4(
    bs4_scraper: bs4_pipeline.BeautifulSoupPipeline,
    load_fixture_html: pytest.fixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that BeautifulSoup scraper correctly extracts all fields from a full product page."""

    html = load_fixture_html("product_full.html")
    monkeypatch.setattr(bs4_scraper, "get_page_content", lambda url: html)

    product, activity = bs4_scraper.scrape_product_page("https://example.com/p1")
    assert activity is None
    assert product is not None

    assert product["name"] == "Test Product Name"
    assert isinstance(product["price"], float) and product["price"] == 1999.0
    assert product["discount_percent"] == 20
    assert product["rating"] == 4.5
    assert product["rating_count"] == 123
    assert product["review_count"] == 12
    assert product["image_url"].startswith("https://")
    assert (
        isinstance(product["highlights"], dict)
        and product["highlights"]["Brand"] == "TestBrand"
    )
    assert product["description"]


def test_missing_price_sets_none_and_logs_activity(
    bs4_scraper: BeautifulSoupScraper,
    load_fixture_html: callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Test that BeautifulSoup scraper handles missing price field by returning None and logging activity.
    """

    html = load_fixture_html("product_missing_price.html")
    monkeypatch.setattr(bs4_scraper, "get_page_content", lambda url: html)

    product, activity = bs4_scraper.scrape_product_page("https://example.com/p2")
    assert product is None
    assert activity is not None
    assert activity["activity_type"] == "FIELD_MISSING"


def test_missing_rating_defaults_to_zero(
    bs4_scraper: BeautifulSoupScraper,
    load_fixture_html: callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """
    Test that BeautifulSoup scraper handles missing rating field by defaulting to 0.0.
    """

    html = load_fixture_html("product_missing_rating.html")
    monkeypatch.setattr(bs4_scraper, "get_page_content", lambda url: html)

    product, activity = bs4_scraper.scrape_product_page("https://example.com/p3")
    # Current implementation uses 0.0 when rating is missing
    assert product is not None
    assert product["rating"] == 0.0
    assert activity is None
