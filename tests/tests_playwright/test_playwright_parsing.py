from typing import Any
from pytest import MonkeyPatch
from playwright_scrapper.scraper import SnapdealScraper
from constants.constants import PlaywrightSelectors


class FakeElem:
    def __init__(self, text=None, attrs=None) -> None:
        self._text = text
        self._attrs = attrs or {}

    def text_content(self) -> None | Any:
        if isinstance(self._text, Exception):
            raise self._text
        return self._text

    def get_attribute(self, name) -> Any | None:
        return self._attrs.get(name)


class FakeLocator:
    def __init__(self, elem) -> None:
        self._elem = elem

    @property
    def first(self) -> Any:
        return self._elem

    def get_attribute(self, name) -> Any | None:
        return self._elem.get_attribute(name)

    def text_content(self) -> None | Any:
        return self._elem.text_content()

    def all(self) -> Any:
        return self._elem  # for highlights: pass list of FakeElem as _elem


class FakePage:
    def __init__(self, mapping) -> None:
        self._mapping = mapping
        self._closed = False

    def goto(self, url) -> None:
        return None

    def wait_for_load_state(self, state) -> None:
        return None

    def locator(self, selector) -> FakeLocator:
        elem = self._mapping.get(selector)
        if isinstance(elem, list):
            return FakeLocator(elem)
        return FakeLocator(elem)

    def close(self) -> None:
        self._closed = True


class FakeContext:
    def __init__(self, page) -> None:
        self._page = page

    def new_page(self) -> FakePage:
        return self._page


def test_playwright_extract_full_fields(monkeypatch: MonkeyPatch) -> None:
    """Test that Playwright scraper correctly extracts all fields from a full product page."""

    scraper = SnapdealScraper(run_id="run-pw")

    mapping = {
        PlaywrightSelectors.NAME_SELECTOR: FakeElem(attrs={"title": "P1"}),
        PlaywrightSelectors.PRICE_SELECTOR: FakeElem(text="1,999"),
        PlaywrightSelectors.DISCOUNT_SELECTOR: FakeElem(text="20%"),
        PlaywrightSelectors.RATING_VALUE_SELECTOR: FakeElem(text="4.5"),
        PlaywrightSelectors.RATING_COUNT_SELECTOR: FakeElem(text="123"),
        PlaywrightSelectors.REVIEW_COUNT_SELECTOR: FakeElem(text="12"),
        PlaywrightSelectors.IMAGE_URL_SELECTOR: FakeElem(
            attrs={"src": "https://example.com/i.jpg"}
        ),
        PlaywrightSelectors.HIGHLIGHTS_SELECTOR: [
            FakeElem(text="Brand: B"),
            FakeElem(text="Color: C"),
        ],
        PlaywrightSelectors.DESCRIPTION_SELECTOR: FakeElem(text="Desc"),
    }

    fake_page = FakePage(mapping)
    scraper.context = FakeContext(fake_page)

    product, activity = scraper.extract_product_data("https://example.com/p1")
    assert activity is None
    assert product is not None
    assert product["name"] == "P1"
    assert product["price"] == 1999.0
    assert product["discount_percent"] == 20
    assert product["rating"] == 4.5
    assert product["rating_count"] == 123
    assert product["review_count"] == 12
    assert product["image_url"].startswith("https://")
    assert product["highlights"]["Brand"] == "B"
    assert product["description"] == "Desc"


def test_playwright_missing_price_logs_activity(monkeypatch: MonkeyPatch) -> None:
    """Test that Playwright scraper handles missing price field by returning None and logging activity."""

    scraper = SnapdealScraper(run_id="run-pw")

    mapping = {
        PlaywrightSelectors.NAME_SELECTOR: FakeElem(attrs={"title": "P1"}),
        # Simulate missing price via exception on text_content
        PlaywrightSelectors.PRICE_SELECTOR: FakeElem(text=Exception("missing")),
        PlaywrightSelectors.DISCOUNT_SELECTOR: FakeElem(text="20%"),
        PlaywrightSelectors.RATING_VALUE_SELECTOR: FakeElem(text="4.5"),
        PlaywrightSelectors.RATING_COUNT_SELECTOR: FakeElem(text="123"),
        PlaywrightSelectors.REVIEW_COUNT_SELECTOR: FakeElem(text="12"),
        PlaywrightSelectors.IMAGE_URL_SELECTOR: FakeElem(
            attrs={"src": "https://example.com/i.jpg"}
        ),
        PlaywrightSelectors.HIGHLIGHTS_SELECTOR: [FakeElem(text="Brand: B")],
        PlaywrightSelectors.DESCRIPTION_SELECTOR: FakeElem(text="Desc"),
    }

    fake_page = FakePage(mapping)
    scraper.context = FakeContext(fake_page)

    product, activity = scraper.extract_product_data("https://example.com/p2")
    assert product is None
    assert activity is not None
    assert activity["activity_type"] == "FIELD_MISSING"
