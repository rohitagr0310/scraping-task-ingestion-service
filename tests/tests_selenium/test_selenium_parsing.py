from pytest import MonkeyPatch
from selenium_scrapper.scraper import SnapdealScraper
from constants.constants import SeleniumSelectors


class FakeWebElem:
    def __init__(self, text=None, attrs=None) -> None:
        """A fake web element to simulate Selenium WebElement behavior."""

        self.text: str | None = text
        self._attrs: dict[str, str] = attrs or {}

    def get_attribute(self, name) -> str | None:
        """Simulate get_attribute method of Selenium WebElement."""

        return self._attrs.get(name)


class FakeSwitchTo:
    def __init__(self, driver) -> None:
        """A fake switch_to object to simulate Selenium's switch_to behavior."""

        self._driver = driver

    def window(self, handle) -> None:
        """Simulate switching to a different window/tab."""

        self._driver._current = handle


class FakeDriver:
    def __init__(self, mapping: dict[str, FakeWebElem | list[FakeWebElem]]) -> None:
        """A fake Selenium WebDriver to simulate browser interactions."""

        self._mapping = mapping
        self.window_handles = ["main"]
        self._current = "main"
        self.switch_to = FakeSwitchTo(self)
        self._closed_tabs = []

    def execute_script(self, script: str) -> None:
        """Simulate executing JavaScript in the browser context."""

        if script.startswith("window.open"):
            self.window_handles.append("tab")
        return None

    def get(self, url: str) -> None:
        """Simulate navigating to a URL."""

        return None

    def find_element(self, by=None, value=None) -> FakeWebElem | list[FakeWebElem]:
        """Simulate finding a single web element."""

        return self._mapping[value]

    def find_elements(self, by=None, value=None) -> list[FakeWebElem]:
        """Simulate finding multiple web elements."""

        elems = self._mapping.get(value, [])
        return elems

    def close(self) -> None:
        """Simulate closing the current browser tab."""

        self._closed_tabs.append(self._current)


def test_selenium_extract_full_fields(monkeypatch: MonkeyPatch) -> None:
    """Test that Selenium scraper correctly extracts all fields from a full product page."""

    scraper = SnapdealScraper(run_id="run-se")

    mapping = {
        SeleniumSelectors.NAME_SELECTOR: FakeWebElem(text=None, attrs={"title": "P1"}),
        SeleniumSelectors.PRICE_SELECTOR: FakeWebElem(text="1,999"),
        SeleniumSelectors.DISCOUNT_SELECTOR: FakeWebElem(text="20%"),
        SeleniumSelectors.RATING_VALUE_SELECTOR: FakeWebElem(text="4.5"),
        SeleniumSelectors.RATING_COUNT_SELECTOR: FakeWebElem(text="123"),
        SeleniumSelectors.REVIEW_COUNT_SELECTOR: FakeWebElem(text="12"),
        SeleniumSelectors.IMAGE_URL_SELECTOR: FakeWebElem(
            text=None, attrs={"src": "https://example.com/i.jpg"}
        ),
        SeleniumSelectors.HIGHLIGHTS_SELECTOR: [
            FakeWebElem(text="Brand: B"),
            FakeWebElem(text="Color: C"),
        ],
        SeleniumSelectors.DESCRIPTION_SELECTOR: FakeWebElem(text="Desc"),
    }

    scraper.driver = FakeDriver(mapping)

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


def test_selenium_missing_price_logs_activity(monkeypatch: MonkeyPatch) -> None:
    """Test that Selenium scraper handles missing price field by returning None and logging activity."""

    scraper = SnapdealScraper(run_id="run-se")

    mapping = {
        SeleniumSelectors.NAME_SELECTOR: FakeWebElem(text=None, attrs={"title": "P1"}),
        # Price missing -> element absent mapping; use KeyError via find_element
        SeleniumSelectors.DISCOUNT_SELECTOR: FakeWebElem(text="20%"),
        SeleniumSelectors.RATING_VALUE_SELECTOR: FakeWebElem(text="4.5"),
        SeleniumSelectors.RATING_COUNT_SELECTOR: FakeWebElem(text="123"),
        SeleniumSelectors.REVIEW_COUNT_SELECTOR: FakeWebElem(text="12"),
        SeleniumSelectors.IMAGE_URL_SELECTOR: FakeWebElem(
            text=None, attrs={"src": "https://example.com/i.jpg"}
        ),
        SeleniumSelectors.HIGHLIGHTS_SELECTOR: [FakeWebElem(text="Brand: B")],
        SeleniumSelectors.DESCRIPTION_SELECTOR: FakeWebElem(text="Desc"),
    }

    scraper.driver = FakeDriver(mapping)

    product, activity = scraper.extract_product_data("https://example.com/p2")
    assert product is None
    assert activity is not None
    assert activity["activity_type"] == "FIELD_MISSING"
