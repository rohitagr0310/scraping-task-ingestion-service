"""Snapdeal Category Page Spider"""

import scrapy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))
from constants.constants import (
    CATEGORY_ID,
    PAGE_SIZE,
    BASE_SEARCH_URL,
    MAX_PRODUCTS_PER_RUN,
    BatchSizes,
    ScrapySelectors,
    ToolTypes,
)
from database.db import DatabaseUtils
from constants.db_constants import TableNames


class SnapdealCategorySpider(scrapy.Spider):
    """Spider to scrape product listings from a Snapdeal category page."""

    name = "snapdeal_category"
    allowed_domains = ["snapdeal.com"]

    def __init__(self, run_id=None, fallback=None, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)

        # Store run_id
        self.run_id = run_id if run_id else "unknown"
        self.logger.info(f"Spider initialized with run_id: {self.run_id}")

        # Determine mode (fresh or fallback)
        self.is_fallback_mode = fallback and fallback.lower() == "true"

        self.db = DatabaseUtils()
        self.table_name = TableNames.SCRAPY_SCRAPED_PRODUCTS.value

        # For fresh mode: get URLs from both product table AND activity_log
        if not self.is_fallback_mode:
            product_urls = self.db.get_product_urls_for_tool(ToolTypes.SCRAPY.value)
            activity_urls = self.db.get_all_activity_urls_for_tool(
                ToolTypes.SCRAPY.value
            )
            self.existing_urls = product_urls.union(activity_urls)

            self.logger.info(
                f"Fresh mode: Found {len(product_urls)} existing products and "
                f"{len(activity_urls)} activity URLs for {ToolTypes.SCRAPY.value} "
                f"(total unique={len(self.existing_urls)})"
            )

            # Minimal state to collect NEW URLs first, then parse
            self.max_new = MAX_PRODUCTS_PER_RUN
            self.new_urls_collected: set[str] = set()
            self.products_scrapping_started = False
            self.expected_listing_pages = 0  # Track how many listing pages we'll fetch
            self.completed_listing_pages = 0  # Track how many have completed
        else:
            # Fallback mode: get failed URLs from activity_log
            self.existing_urls = set()
            self.logger.info(
                "Fallback mode: Will retry failed products from activity_log"
            )

    def start_requests(self):
        """Start requests based on mode (fresh or fallback)."""

        if self.is_fallback_mode:
            # Fallback mode: get failed URLs and scrape them directly
            failed_urls = self.db.get_failed_products_for_retry(
                tool_used=ToolTypes.SCRAPY.value
            )

            if not failed_urls:
                self.logger.info("No failed products to retry")
                return

            self.logger.info(
                f"Fallback mode: Found {len(failed_urls)} products to retry"
            )

            for url in failed_urls:
                yield scrapy.Request(url=url, callback=self.parse_product_fallback)
        else:
            # Fresh mode: scrape category pages for new products
            url = f"{BASE_SEARCH_URL}/{CATEGORY_ID}/0/{PAGE_SIZE}"
            yield scrapy.Request(url=url, callback=self.parse_total_pages)

    def parse_total_pages(self, response: scrapy.http.Response):
        """
        Parse total product count and generate paginated requests (full pages + remainder).
        Adds `is_last` meta so we can schedule parsing once collection is done.

        :param response: Response object from Scrapy
        """

        total_count_text = response.css(ScrapySelectors.TOTAL_COUNT_SELECTOR).get()

        if not total_count_text:
            self.logger.error("Could not find total product count")
            return

        total_count = int(total_count_text.strip())
        self.total_products = total_count

        self.logger.info(
            f"Total products found: {total_count}, targeting: {MAX_PRODUCTS_PER_RUN} NEW unique URLs"
        )

        # Calculate total listing pages available in the category
        full_pages = total_count // PAGE_SIZE
        remainder = total_count % PAGE_SIZE
        total_pages_available = full_pages + (1 if remainder > 0 else 0)

        # We don't know how many pages we'll need to get 100 NEW URLs
        # So we'll fetch pages dynamically until we hit the target
        self.expected_listing_pages = total_pages_available
        self.current_page = 0  # Track which page we're on

        self.logger.info(
            f"Total listing pages available: {total_pages_available}, "
            f"will fetch until we collect {MAX_PRODUCTS_PER_RUN} NEW URLs"
        )

        # Process the first page (page 0) that we already have
        self.parse_listing(response)

        # Schedule next few pages (we'll schedule more dynamically if needed)
        # Start with a batch of 5-10 pages

        for page in range(1, BatchSizes.PAGE_AT_A_TIME + 1):
            if page < full_pages:
                start = page * PAGE_SIZE
                url = f"{BASE_SEARCH_URL}/{CATEGORY_ID}/{start}/{PAGE_SIZE}"
                yield scrapy.Request(url=url, callback=self.parse_listing)

        # Last partial page if within initial batch
        if remainder > 0 and BatchSizes.PAGE_AT_A_TIME >= full_pages:
            start = full_pages * PAGE_SIZE
            url = f"{BASE_SEARCH_URL}/{CATEGORY_ID}/{start}/{remainder}"
            yield scrapy.Request(url=url, callback=self.parse_listing)

    def parse_listing(self, response: scrapy.http.Response):
        """
        Collect NEW unique URLs from listing pages; schedule product parsing once
        we've collected up to `max_new` unique NEW URLs

        :param response: Response object from Scrapy
        """

        product_links = response.css(ScrapySelectors.PRODUCT_LINKS_SELECTOR).getall()
        self.logger.info(f"Found {len(product_links)} products on listing page")

        # Collect NEW URLs only (skip already scraped and duplicates in this run)

        for link in product_links:
            if link.startswith("/"):
                full_url = f"https://www.snapdeal.com{link}"
            else:
                full_url = link

            if full_url in self.existing_urls:
                continue
            if full_url in self.new_urls_collected:
                continue

            # Collect this NEW URL
            if len(self.new_urls_collected) < self.max_new:
                self.new_urls_collected.add(full_url)

        # Increment completed pages counter
        self.completed_listing_pages += 1
        self.logger.info(
            f"Page {self.completed_listing_pages}: found {len(self.new_urls_collected)} new URLs, "
            f"total collected: {len(self.new_urls_collected)}/{self.max_new}"
        )

        # Check if we've reached target
        reached_target = len(self.new_urls_collected) >= self.max_new

        if reached_target and not self.products_scrapping_started:
            # We have enough URLs, start scraping products
            self.products_scrapping_started = True
            self.logger.info(
                f"Target reached! Collected {len(self.new_urls_collected)} NEW URLs. "
                f"Starting product scraping..."
            )
            for full_url in self.new_urls_collected:
                yield scrapy.Request(url=full_url, callback=self.parse_product)

        elif not reached_target and not self.products_scrapping_started:
            # Haven't reached target yet, schedule more listing pages if available
            # Check if we need to fetch more pages

            current_scheduled = self.completed_listing_pages + BatchSizes.PAGE_AT_A_TIME

            if current_scheduled <= self.expected_listing_pages:
                # Schedule next batch of listing pages
                full_pages = self.total_products // PAGE_SIZE

                for offset in range(BatchSizes.PAGE_AT_A_TIME):
                    page_num = self.completed_listing_pages + offset
                    if page_num < full_pages:
                        start = page_num * PAGE_SIZE
                        url = f"{BASE_SEARCH_URL}/{CATEGORY_ID}/{start}/{PAGE_SIZE}"
                        self.logger.info(
                            f"Scheduling additional listing page {page_num}"
                        )
                        yield scrapy.Request(
                            url=url, callback=self.parse_listing, priority=10
                        )
            else:
                # We've fetched all available pages but haven't reached target
                # This means there aren't enough NEW products - start scraping what we have
                if self.completed_listing_pages >= self.expected_listing_pages:
                    self.products_scrapping_started = True
                    self.logger.info(
                        f"Reached end of listing pages. Collected {len(self.new_urls_collected)} NEW URLs. "
                        f"Starting product scraping..."
                    )
                    for full_url in self.new_urls_collected:
                        yield scrapy.Request(url=url, callback=self.parse_product)

    def parse_product(self, response: scrapy.http.Response):
        """
        Parse Snapdeal Product Detail Page

        :param response: Response object from Scrapy
        """

        raw_highlights = response.css(ScrapySelectors.HIGHLIGHTS_SELECTOR).getall()

        name = response.css(ScrapySelectors.NAME_SELECTOR).get()
        highlights = {}
        for item in raw_highlights:
            item = item.strip()
            if ":" in item:
                key, value = item.split(":", 1)
                highlights[key.strip()] = value.strip()
            else:
                highlights["Brand"] = item

        price_elem = response.css(ScrapySelectors.PRICE_SELECTOR).get()
        price = None
        if price_elem:
            price_text = price_elem.replace(",", "")
            try:
                price = float(price_text)
            except ValueError:
                pass

        discount_elem = response.css(ScrapySelectors.DISCOUNT_SELECTOR).get()
        discount_percent = 0
        if discount_elem:
            discount_text = discount_elem.replace("%", "")
            try:
                discount_percent = int(discount_text)
            except ValueError:
                pass

        rating_elem = response.css(ScrapySelectors.RATING_VALUE_SELECTOR).get()
        rating = 0.0
        if rating_elem:
            try:
                rating = float(rating_elem)
            except ValueError:
                pass

        rating_count_elem = response.css(ScrapySelectors.RATING_COUNT_SELECTOR).get()
        rating_count = 0
        if rating_count_elem:
            try:
                rating_count = int(rating_count_elem.replace(",", ""))
            except ValueError:
                pass

        review_count_elem = response.css(ScrapySelectors.REVIEW_COUNT_SELECTOR).get()
        review_count = 0
        if review_count_elem:
            try:
                review_count = int(review_count_elem.replace(",", ""))
            except ValueError:
                pass

        image_elem = response.css(ScrapySelectors.IMAGE_URL_SELECTOR).get()
        image_url = image_elem if image_elem else None

        desc_elems = response.css(ScrapySelectors.DESCRIPTION_SELECTOR).getall()
        description = None
        if desc_elems:
            description = " ".join([elem.strip() for elem in desc_elems])

        self.logger.info(f"Product {name} Scraped Successfully")

        yield {
            "url": response.url,
            "name": name,
            "price": price,
            "discount_percent": discount_percent,
            "rating": rating,
            "rating_count": rating_count,
            "review_count": review_count,
            "image_url": image_url,
            "highlights": highlights,
            "description": description,
            "is_retry": False,  # Flag for fresh scraping
        }

    def parse_product_fallback(self, response: scrapy.http.Response):
        """
        Parse Snapdeal Product Detail Page during fallback/retry mode.
        Similar to parse_product but flags the item as a retry.

        :param response: Response object from Scrapy
        """

        raw_highlights = response.css(ScrapySelectors.HIGHLIGHTS_SELECTOR).getall()

        name = response.css(ScrapySelectors.NAME_SELECTOR).get()
        highlights = {}
        for item in raw_highlights:
            item = item.strip()
            if ":" in item:
                key, value = item.split(":", 1)
                highlights[key.strip()] = value.strip()
            else:
                highlights["Brand"] = item

        price_elem = response.css(ScrapySelectors.PRICE_SELECTOR).get()
        price = None
        if price_elem:
            price_text = price_elem.replace(",", "")
            try:
                price = float(price_text)
            except ValueError:
                pass

        discount_elem = response.css(ScrapySelectors.DISCOUNT_SELECTOR).get()
        discount_percent = 0
        if discount_elem:
            discount_text = discount_elem.replace("%", "")
            try:
                discount_percent = int(discount_text)
            except ValueError:
                pass

        rating_elem = response.css(ScrapySelectors.RATING_VALUE_SELECTOR).get()
        rating = 0.0
        if rating_elem:
            try:
                rating = float(rating_elem)
            except ValueError:
                pass

        rating_count_elem = response.css(ScrapySelectors.RATING_COUNT_SELECTOR).get()
        rating_count = 0
        if rating_count_elem:
            try:
                rating_count = int(rating_count_elem.replace(",", ""))
            except ValueError:
                pass

        review_count_elem = response.css(ScrapySelectors.REVIEW_COUNT_SELECTOR).get()
        review_count = 0
        if review_count_elem:
            try:
                review_count = int(review_count_elem.replace(",", ""))
            except ValueError:
                pass

        image_elem = response.css(ScrapySelectors.IMAGE_URL_SELECTOR).get()
        image_url = image_elem if image_elem else None

        desc_elems = response.css(ScrapySelectors.DESCRIPTION_SELECTOR).getall()
        description = None
        if desc_elems:
            description = " ".join([elem.strip() for elem in desc_elems])

        self.logger.info(f"Product {name} Scraped Successfully (Retry)")

        yield {
            "url": response.url,
            "name": name,
            "price": price,
            "discount_percent": discount_percent,
            "rating": rating,
            "rating_count": rating_count,
            "review_count": review_count,
            "image_url": image_url,
            "highlights": highlights,
            "description": description,
            "is_retry": True,  # Flag for retry scraping
        }
