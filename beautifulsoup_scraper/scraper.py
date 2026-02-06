"""
BeautifulSoup-based Snapdeal scraper with threading.
"""

import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Optional, Tuple
import os
import sys
import time

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from constants.constants import (
    CATEGORY_ID,
    PAGE_SIZE,
    BASE_SEARCH_URL,
    BeautifulSoupSelectors,
    ToolTypes,
    ActivityTypes,
)
from utility.logging_utils import get_logger


session = requests.Session()
session.headers.update(
    {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
    }
)


class BeautifulSoupScraper:
    """
    BeautifulSoup-based scraper for Snapdeal product listings and details.
    """

    def __init__(self, run_id: str):
        """Initialize scraper with run ID.

        :param run_id: UUID string of the current scraper run
        """
        self.run_id = run_id
        self.logger = get_logger(__name__, run_id=str(run_id))

    def get_page_content(self, url: str, max_retries: int = 3) -> Optional[str]:
        """Fetch page content with retry logic.

        :param url: URL to fetch.
        :param max_retries: Maximum number of retries.

        :rtype: Optional[str]
        :returns: Page content as string or None if failed.
        """

        for attempt in range(max_retries):
            try:
                response = session.get(url, timeout=30)
                response.raise_for_status()
                return response.text
            except requests.RequestException as e:
                self.logger.warning(f"Attempt {attempt + 1} failed to fetch {url}: {e}")
                if attempt + 1 < max_retries:
                    sleep_time = attempt * 2
                    self.logger.info(f"Retrying in {sleep_time} seconds...")
                    time.sleep(sleep_time)
                else:
                    self.logger.error(
                        f"Failed to fetch {url} after {max_retries} attempts"
                    )
                    return None

    def get_total_products(self) -> Optional[int]:
        """Get total number of products from the first page.

        :rtype: Optional[int]
        :returns: Total product count or None if failed.
        """

        url = f"{BASE_SEARCH_URL}/{CATEGORY_ID}/0/{PAGE_SIZE}"
        content = self.get_page_content(url)

        if not content:
            return None

        soup = BeautifulSoup(content, "html.parser")
        total_count_elem = soup.select_one(BeautifulSoupSelectors.TOTAL_COUNT_SELECTOR)

        if not total_count_elem:
            self.logger.error("Could not find total product count element")
            return None

        try:
            total_count = int(total_count_elem.get_text().strip())
            self.logger.info(f"Total products found: {total_count}")
            return total_count
        except ValueError as e:
            self.logger.error(f"Failed to parse total count: {e}")
            return None

    def scrape_listing_page(self, start: int, size: int) -> List[str]:
        """Scrape a single listing page and return product URLs.

        :param start: Starting index for pagination.
        :param size: Number of products to fetch.

        :rtype: List[str]
        :returns: List of product URLs.
        """

        url = f"{BASE_SEARCH_URL}/{CATEGORY_ID}/{start}/{size}"
        content = self.get_page_content(url)

        if not content:
            return []

        soup = BeautifulSoup(content, "html.parser")
        product_links = soup.select(BeautifulSoupSelectors.PRODUCT_LINKS_SELECTOR)

        urls = []
        for link in product_links:
            href = link.get("href")
            if href:
                # Ensure full URL
                if href.startswith("/"):
                    href = f"https://www.snapdeal.com{href}"
                urls.append(href)

        self.logger.info(f"Found {len(urls)} products on page starting at {start}")
        return urls

    def scrape_product_page(self, url: str) -> Tuple[Optional[Dict], Optional[Dict]]:
        """Scrape individual product page and return product data and activity log if failed.

        :param url: Product page URL.

        :rtype: Tuple[Optional[Dict], Optional[Dict]]
        :returns: Tuple containing product data dictionary and activity log dictionary if failed.
        """

        content = self.get_page_content(url)

        if not content:
            activity = {
                "tool_used": ToolTypes.BEAUTIFULSOUP.value,
                "activity_type": ActivityTypes.PRODUCT_NOT_FOUND.value,
                "product": {},
                "product_url": url,
            }
            return None, activity

        soup = BeautifulSoup(content, "html.parser")

        try:
            # Extract name
            name_elem = soup.select_one(BeautifulSoupSelectors.NAME_SELECTOR)
            name = name_elem.get("title") if name_elem else None

            # Extract highlights
            raw_highlights = soup.select(BeautifulSoupSelectors.HIGHLIGHTS_SELECTOR)
            highlights = {}
            for item in raw_highlights:
                text = item.get_text().strip()
                if ":" in text:
                    key, value = text.split(":", 1)
                    highlights[key.strip()] = value.strip()
                else:
                    highlights["Brand"] = text

            # Extract price
            price_elem = soup.select_one(BeautifulSoupSelectors.PRICE_SELECTOR)
            price = None
            if price_elem:
                price_text = price_elem.get_text().replace(",", "")
                try:
                    price = float(price_text)
                except ValueError:
                    pass

            # Extract discount
            discount_elem = soup.select_one(BeautifulSoupSelectors.DISCOUNT_SELECTOR)
            discount_percent = 0
            if discount_elem:
                discount_text = discount_elem.get_text().replace("%", "")
                try:
                    discount_percent = int(discount_text)
                except ValueError:
                    pass

            # Extract rating
            rating_elem = soup.select_one(BeautifulSoupSelectors.RATING_VALUE_SELECTOR)
            rating = 0.0
            if rating_elem:
                try:
                    rating = float(rating_elem.get_text())
                except ValueError:
                    pass

            # Extract rating count
            rating_count_elem = soup.select_one(
                BeautifulSoupSelectors.RATING_COUNT_SELECTOR
            )
            rating_count = 0
            if rating_count_elem:
                try:
                    rating_count = int(rating_count_elem.get_text())
                except ValueError:
                    pass

            # Extract review count
            review_count_elem = soup.select_one(
                BeautifulSoupSelectors.REVIEW_COUNT_SELECTOR
            )
            review_count = 0
            if review_count_elem:
                try:
                    review_count = int(review_count_elem.get_text())
                except ValueError:
                    pass

            # Extract image URL
            image_elem = soup.select_one(BeautifulSoupSelectors.IMAGE_URL_SELECTOR)
            image_url = image_elem.get("src") if image_elem else None

            # Extract description
            desc_elems = soup.select(BeautifulSoupSelectors.DESCRIPTION_SELECTOR)
            description = None
            if desc_elems:
                desc_texts = [
                    elem.get_text().strip()
                    for elem in desc_elems
                    if elem.get_text().strip()
                ]
                if desc_texts:
                    description = " ".join(desc_texts).replace("\t", "").strip()

            product_data = {
                "url": url,
                "name": name,
                "price": price,
                "discount_percent": discount_percent,
                "rating": rating,
                "rating_count": rating_count,
                "review_count": review_count,
                "image_url": image_url,
                "highlights": highlights if highlights else None,
                "description": description,
            }

            self.logger.info(f"Product '{name}' scraped successfully")

            if any(v is None for v in product_data.values()):
                activity = {
                    "tool_used": ToolTypes.BEAUTIFULSOUP.value,
                    "activity_type": ActivityTypes.FIELD_MISSING.value,
                    "product": product_data,
                    "product_url": url,
                }
                return None, activity

            return product_data, None

        except Exception as e:
            self.logger.error(f"Error scraping product {url}: {e}")
            activity = {
                "tool_used": ToolTypes.BEAUTIFULSOUP.value,
                "activity_type": ActivityTypes.FIELD_MISSING.value,
                "product": {},
                "product_url": url,
            }
            return None, activity

    def scrape_all_products(
        self, total_products: int, existing_urls: set[str], target_new: int
    ) -> List[str]:
        """Collect up to ``target_new`` NEW product URLs.

        This method is responsible only for discovery of product URLs based on the
        listing pages. It does NOT fetch product details. The caller is expected to
        iterate over the returned URLs and call ``scrape_product_page`` for each
        one, streaming products into the pipeline as they are scraped.

        ``total_products`` must be the actual total products reported by
        :meth:`get_total_products`. This allows us to respect Snapdeal's
        pagination behaviour where the last page must use the *remainder* size.

        Example: if a category has 806 products and ``PAGE_SIZE`` is 20, the
        listing pages are:

        - start=0,  size=20
        - ...
        - start=780, size=20
        - start=800, size=6  (remainder page)

        Calling ``start=800, size=20`` would fail, so we always compute the
        final page size from ``total_products``.

        :param total_products: Total number of products in the category.
        :param existing_urls: Set of already existing product URLs to avoid duplicates.
        :param target_new: Maximum number of NEW product URLs to collect.

        :rtype: List[str]
        :returns: List of NEW product URLs to be scraped.
        """

        if total_products <= 0 or target_new <= 0:
            self.logger.info("No listing pages to process (non-positive totals)")
            return []

        # Compute listing pages using the REAL total_products so that the
        # final page uses the remainder size (e.g. start=800, size=6).
        full_pages = total_products // PAGE_SIZE
        remainder = total_products % PAGE_SIZE

        pages: List[Tuple[int, int]] = []
        for page in range(full_pages):
            start = page * PAGE_SIZE
            pages.append((start, PAGE_SIZE))
        if remainder > 0:
            start = full_pages * PAGE_SIZE
            pages.append((start, remainder))

        if not pages:
            self.logger.info("No listing pages to process within category total")
            return []

        # Collect NEW URLs only, stopping once we've reached target_new
        new_urls: List[str] = []
        seen_in_run: set[str] = set()

        for start, size in pages:
            if len(new_urls) >= target_new:
                break

            urls = self.scrape_listing_page(start, size)
            self.logger.info(f"Listing start={start} size={size}: got {len(urls)} URLs")

            for url in urls:
                if url in existing_urls:
                    continue
                if url in seen_in_run:
                    continue
                seen_in_run.add(url)
                new_urls.append(url)
                if len(new_urls) >= target_new:
                    break

        self.logger.info(
            f"Collected NEW URLs: {len(new_urls)} / target {target_new} (category total {total_products})"
        )

        if not new_urls:
            self.logger.info("No new products to scrape")
            return []

        # Caller will now scrape product detail pages one by one using these URLs
        return new_urls

    def scrape_fallback_products(
        self, urls: List[str], max_workers: int = 10
    ) -> Tuple[List[Dict], List[Dict]]:
        """Scrape specific product URLs for retry (fallback mode).

        :param urls: List of product URLs to retry
        :param max_workers: Maximum number of threads for concurrent scraping

        :rtype: Tuple[List[Dict], List[Dict]]
        :returns: Tuple containing list of scraped products and activity logs
        """
        if not urls:
            self.logger.info("No URLs provided for fallback scraping")
            return [], []

        self.logger.info(f"Starting fallback scraping for {len(urls)} products...")

        products: List[Dict] = []
        activities: List[Dict] = []

        # Scrape products concurrently
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            product_futures = [
                executor.submit(self.scrape_product_page, url) for url in urls
            ]

            for future in as_completed(product_futures):
                product, activity = future.result()
                if product:
                    products.append(product)
                if activity:
                    activities.append(activity)

        self.logger.info(
            f"Fallback scraping complete: {len(products)} succeeded, "
            f"{len(activities)} failed"
        )

        return products, activities
