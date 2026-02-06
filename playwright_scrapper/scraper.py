"""
Playwright-based web scraper for Snapdeal products.
"""

import os
import sys
from datetime import datetime
from typing import Dict, Set, Optional, List, Tuple
from playwright.sync_api import sync_playwright, Browser, Page, BrowserContext

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utility.time_utils import wait
from utility.logging_utils import get_logger
from constants.constants import (
    BASE_CATEGORY_URL,
    ActivityTypes,
    PlaywrightSelectors,
    MAX_PRODUCTS_PER_RUN,
    HEADLESS,
    ToolTypes,
)
from playwright_scrapper.pipeline import PlaywrightPipeline


class SnapdealScraper:
    """Playwright-based web scraper for Snapdeal products."""

    def __init__(
        self,
        headless: bool = HEADLESS,
        max_count: int = MAX_PRODUCTS_PER_RUN,
        run_id: str | None = None,
    ):
        """
        Initialize the scraper with configuration.

        :param headless: Run browser in headless mode
        :param max_count: Maximum number of products to scrape
        """

        self.headless = headless
        self.max_count = max_count
        self.logger = get_logger(__name__, run_id=str(run_id) if run_id else None)
        # This internal pipeline is used only to compute existing URLs for
        # de-duplication. The actual inserts for a run are performed by the
        # pipeline managed in run.py, which is run-aware and carries run_id.
        self.pipeline = PlaywrightPipeline()
        self.existing_urls = self.pipeline.get_existing_urls()
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    def setup_browser(self):
        """Setup and configure Playwright browser.

        :returns: Tuple of (playwright, browser, context, page)
        """

        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=self.headless)
        self.context = self.browser.new_context()
        self.page = self.context.new_page()
        self.logger.info("Playwright browser initialized successfully")
        return self.playwright, self.browser, self.context, self.page

    def extract_product_data(
        self, product_url: str
    ) -> Tuple[Optional[Dict], Optional[Dict]]:
        """
        Extract data from individual product page.

        :param product_url: URL of the product page

        :rtype: Tuple[Optional[Dict], Optional[Dict]]
        :returns: Tuple containing product data dictionary and activity log dictionary if failed.
        """

        # Open product in new page
        product_page = self.context.new_page()

        try:
            product_page.goto(product_url)
            product_page.wait_for_load_state("domcontentloaded")
            self.logger.info(f"Scraping product data from {product_url}")

            product_data = {
                "url": product_url,
                "name": "",
                "price": None,
                "discount_percent": None,
                "rating": None,
                "rating_count": None,
                "review_count": None,
                "image_url": "",
                "highlights": {},
                "description": "",
                "scraped_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            }

            # Extract name
            try:
                name_elem = product_page.locator(PlaywrightSelectors.NAME_SELECTOR)
                product_data["name"] = name_elem.get_attribute("title")
            except Exception:
                product_data["name"] = None

            # Extract price
            try:
                price_elem = product_page.locator(PlaywrightSelectors.PRICE_SELECTOR)
                product_data["price"] = float(
                    price_elem.text_content().replace(",", "")
                )
            except Exception:
                product_data["price"] = None

            # Extract discount
            try:
                discount_elem = product_page.locator(
                    PlaywrightSelectors.DISCOUNT_SELECTOR
                )
                product_data["discount_percent"] = int(
                    discount_elem.text_content().replace("%", "").strip()
                )
            except Exception:
                product_data["discount_percent"] = 0

            # Extract rating
            try:
                rating_elem = product_page.locator(
                    PlaywrightSelectors.RATING_VALUE_SELECTOR
                )
                product_data["rating"] = float(rating_elem.text_content())
            except Exception:
                product_data["rating"] = 0.0

            # Extract rating count
            try:
                rating_count_elem = product_page.locator(
                    PlaywrightSelectors.RATING_COUNT_SELECTOR
                )
                product_data["rating_count"] = int(
                    rating_count_elem.text_content().replace(",", "")
                )
            except Exception:
                product_data["rating_count"] = 0

            # Extract review count
            try:
                review_count_elem = product_page.locator(
                    PlaywrightSelectors.REVIEW_COUNT_SELECTOR
                )
                product_data["review_count"] = int(
                    review_count_elem.text_content().replace(",", "")
                )
            except Exception:
                product_data["review_count"] = 0

            # Extract image URL
            try:
                image_elem = product_page.locator(
                    PlaywrightSelectors.IMAGE_URL_SELECTOR
                ).first
                product_data["image_url"] = image_elem.get_attribute("src")
            except Exception as e:
                self.logger.warning(f"Failed to extract image URL: {e}")
                product_data["image_url"] = None

            # Extract highlights
            try:
                highlight_elems = product_page.locator(
                    PlaywrightSelectors.HIGHLIGHTS_SELECTOR
                ).all()
                highlights = {}
                for elem in highlight_elems:
                    text = elem.text_content().strip()
                    if ":" in text:
                        key, value = text.split(":", 1)
                        highlights[key.strip()] = value.strip()
                product_data["highlights"] = highlights
            except Exception:
                product_data["highlights"] = {}

            # Extract description
            try:
                description_elem = product_page.locator(
                    PlaywrightSelectors.DESCRIPTION_SELECTOR
                )
                product_data["description"] = description_elem.text_content().strip()
            except Exception:
                product_data["description"] = None

            self.logger.info(f"Extracted data for product: {product_data['name']}")

            if any(v is None for v in product_data.values()):
                activity = {
                    "tool_used": ToolTypes.PLAYWRIGHT.value,
                    "activity_type": ActivityTypes.FIELD_MISSING.value,
                    "product": product_data,
                    "product_url": product_url,
                }
                return None, activity

            return product_data, None

        finally:
            # Close product page
            product_page.close()

    def collect_product_links(self) -> Set[str]:
        """
        Collect product links from the category page.

        :rtype: Set[str]
        :returns: Set of product URLs
        """

        product_links = set()

        # Navigate to website
        self.page.goto(BASE_CATEGORY_URL)
        self.page.wait_for_load_state("networkidle")

        # Initial scroll to load content
        self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        wait(2)

        # Wait for pagination text to ensure page is loaded
        self.page.wait_for_selector(
            f".{PlaywrightSelectors.PAGINATION_SELECTOR}", timeout=10000
        )

        # Scroll and collect product links until we reach MAX_PRODUCTS_PER_RUN
        while len(product_links) < self.max_count:
            # Scroll to bottom
            self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            wait(2)

            # Extract product links
            link_elements = self.page.locator(
                PlaywrightSelectors.PRODUCT_LINKS_SELECTOR
            ).all()

            for elem in link_elements:
                href = elem.get_attribute("href")
                if href:
                    if href in self.existing_urls:
                        self.logger.info(f"Skipping already scraped URL: {href}")
                        continue
                    product_links.add(href)
                    if len(product_links) >= self.max_count:
                        break

            # Check if more products can be loaded
            current_height = self.page.evaluate("document.body.scrollHeight")
            wait(2)
            new_height = self.page.evaluate("document.body.scrollHeight")

            # Break if no more content is loading
            if current_height == new_height:
                break

        self.logger.info(f"Found {len(product_links)} product links")
        return product_links

    def close(self):
        """Close browser and playwright instance."""
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
        self.logger.info("Playwright browser closed")

    def scrape_fallback_products(
        self, urls: List[str]
    ) -> Tuple[List[Dict], List[Dict]]:
        """Scrape specific product URLs for retry (fallback mode).

        :param urls: List of product URLs to retry.
        :returns: Tuple of (successful products, failed activities).
        """

        products: List[Dict] = []
        activities: List[Dict] = []

        for url in urls:
            try:
                product, activity = self.extract_product_data(url)
                if product:
                    products.append(product)
                if activity:
                    activities.append(activity)
            except Exception as exc:  # Defensive: unexpected Playwright issues
                self.logger.error(f"Error scraping fallback URL {url}: {exc}")
                activities.append(
                    {
                        "tool_used": ToolTypes.PLAYWRIGHT.value,
                        "activity_type": ActivityTypes.FIELD_MISSING.value,
                        "product": {},
                        "product_url": url,
                    }
                )

        self.logger.info(
            f"Fallback scraping complete: {len(products)} succeeded, {len(activities)} failed again"
        )
        return products, activities
