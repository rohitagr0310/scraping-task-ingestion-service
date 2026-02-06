from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import os
import sys
from datetime import datetime
from typing import Dict, Set, Optional, Tuple, List

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utility.time_utils import wait
from utility.logging_utils import get_logger
from constants.constants import (
    BASE_CATEGORY_URL,
    ActivityTypes,
    SeleniumScripts,
    SeleniumSelectors,
    MAX_PRODUCTS_PER_RUN,
    HEADLESS,
    ToolTypes,
)
from selenium_scrapper.pipeline import SeleniumPipeline


class SnapdealScraper:
    """Selenium-based web scraper for Snapdeal products."""

    def __init__(
        self,
        headless: bool = HEADLESS,
        max_count: int = MAX_PRODUCTS_PER_RUN,
        run_id: str | None = None,
    ):
        """
        Initialize the scraper with configuration.

        Args:
            headless: Run browser in headless mode
            max_count: Maximum number of products to scrape
        """
        self.headless = headless
        self.max_count = max_count
        self.logger = get_logger(__name__, run_id=str(run_id) if run_id else None)
        # This internal pipeline is used only to compute existing URLs for
        # de-duplication. The actual inserts for a run are performed by the
        # pipeline managed in run.py, which is run-aware and carries run_id.
        self.pipeline = SeleniumPipeline()
        self.existing_urls = self.pipeline.get_existing_urls()
        self.driver: Optional[webdriver.Chrome] = None

    def setup_driver(self) -> webdriver.Chrome:
        """Setup and configure Chrome driver.

        :rtype: webdriver.Chrome
        :returns: Configured Chrome WebDriver instance
        """

        chrome_options = Options()
        if self.headless:
            chrome_options.add_argument("--headless")

        service = Service(ChromeDriverManager().install())
        self.driver = webdriver.Chrome(service=service, options=chrome_options)
        self.logger.info("Chrome driver initialized successfully")
        return self.driver

    def extract_product_data(
        self, product_url: str
    ) -> Tuple[Optional[Dict], Optional[Dict]]:
        """
        Extract data from individual product page.

        :param product_url: URL of the product page

        :rtype: Tuple[Optional[Dict], Optional[Dict]]
        :returns: Tuple containing product data dictionary and activity log dictionary if failed.
        """

        # Open product in new tab
        self.driver.execute_script("window.open('');")
        self.driver.switch_to.window(self.driver.window_handles[-1])

        try:
            self.driver.get(product_url)
            wait(2)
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
            try:
                name_elem = self.driver.find_element(
                    By.CSS_SELECTOR, SeleniumSelectors.NAME_SELECTOR
                )
                product_data["name"] = name_elem.get_attribute("title")
            except Exception:
                product_data["name"] = None

            try:
                price_elem = self.driver.find_element(
                    By.CSS_SELECTOR, SeleniumSelectors.PRICE_SELECTOR
                )
                product_data["price"] = float(price_elem.text.replace(",", ""))
            except Exception:
                product_data["price"] = None

            try:
                discount_elem = self.driver.find_element(
                    By.CSS_SELECTOR, SeleniumSelectors.DISCOUNT_SELECTOR
                )
                product_data["discount_percent"] = int(
                    discount_elem.text.replace("%", "").strip()
                )
            except Exception:
                product_data["discount_percent"] = 0

            try:
                rating_elem = self.driver.find_element(
                    By.CSS_SELECTOR, SeleniumSelectors.RATING_VALUE_SELECTOR
                )
                product_data["rating"] = float(rating_elem.text)
            except Exception:
                product_data["rating"] = 0.0

            try:
                rating_count_elem = self.driver.find_element(
                    By.CSS_SELECTOR, SeleniumSelectors.RATING_COUNT_SELECTOR
                )
                product_data["rating_count"] = int(
                    rating_count_elem.text.replace(",", "")
                )
            except Exception:
                product_data["rating_count"] = 0

            try:
                review_count_elem = self.driver.find_element(
                    By.CSS_SELECTOR, SeleniumSelectors.REVIEW_COUNT_SELECTOR
                )
                product_data["review_count"] = int(
                    review_count_elem.text.replace(",", "")
                )
            except Exception:
                product_data["review_count"] = 0

            try:
                image_elem = self.driver.find_element(
                    By.CSS_SELECTOR, SeleniumSelectors.IMAGE_URL_SELECTOR
                )
                product_data["image_url"] = image_elem.get_attribute("src")
            except Exception:
                product_data["image_url"] = None

            try:
                highlight_elems = self.driver.find_elements(
                    By.CSS_SELECTOR, SeleniumSelectors.HIGHLIGHTS_SELECTOR
                )
                highlights = {}
                for elem in highlight_elems:
                    text = elem.text.strip()
                    if ":" in text:
                        key, value = text.split(":", 1)
                        highlights[key.strip()] = value.strip()
                product_data["highlights"] = highlights
            except Exception:
                product_data["highlights"] = {}

            try:
                description_elem = self.driver.find_element(
                    By.CSS_SELECTOR, SeleniumSelectors.DESCRIPTION_SELECTOR
                )
                product_data["description"] = description_elem.text.strip()
            except Exception:
                product_data["description"] = None

            self.logger.info(f"Extracted data for product: {product_data['name']}")

            if any(v is None for v in product_data.values()):
                activity = {
                    "tool_used": ToolTypes.SELENIUM.value,
                    "activity_type": ActivityTypes.FIELD_MISSING.value,
                    "product": product_data,
                    "product_url": product_url,
                }
                return None, activity

            return product_data, None

        finally:
            # Close product tab and switch back to main tab
            self.driver.close()
            self.driver.switch_to.window(self.driver.window_handles[0])

    def collect_product_links(self) -> Set[str]:
        """
        Collect product links from the category page.

        :rtype: Set[str]
        :returns: Set of product URLs
        """

        product_links = set()

        # Navigate to website
        self.driver.get(BASE_CATEGORY_URL)
        wait(2)

        # Initial scroll to load content
        self.driver.execute_script(SeleniumScripts.SCROLL_TO_BOTTOM)

        # Wait for pagination text to ensure page is loaded
        WebDriverWait(self.driver, 10).until(
            EC.presence_of_element_located(
                (By.CLASS_NAME, SeleniumSelectors.PAGINATION_SELECTOR)
            )
        )

        # Scroll and collect product links until we reach MAX_PRODUCTS_PER_RUN
        while len(product_links) < self.max_count:
            # Scroll to bottom
            self.driver.execute_script(SeleniumScripts.SCROLL_TO_BOTTOM)
            wait(2)

            # Extract product links
            link_elements = self.driver.find_elements(
                By.CSS_SELECTOR, SeleniumSelectors.PRODUCT_LINKS_SELECTOR
            )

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
            current_height = self.driver.execute_script(
                SeleniumScripts.GET_SCROLL_HEIGHT
            )
            wait(2)
            new_height = self.driver.execute_script(SeleniumScripts.GET_SCROLL_HEIGHT)

            # Break if no more content is loading
            if current_height == new_height:
                break

        self.logger.info(f"Found {len(product_links)} product links")
        return product_links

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
            except Exception as exc:  # Defensive: unexpected Selenium issues
                self.logger.error(f"Error scraping fallback URL {url}: {exc}")
                activities.append(
                    {
                        "tool_used": ToolTypes.SELENIUM.value,
                        "activity_type": ActivityTypes.FIELD_MISSING.value,
                        "product": {},
                        "product_url": url,
                    }
                )

        self.logger.info(
            f"Fallback scraping complete: {len(products)} succeeded, {len(activities)} failed again"
        )
        return products, activities
