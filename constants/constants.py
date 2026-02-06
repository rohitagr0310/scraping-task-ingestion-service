"""
Constants.
"""

from enum import Enum


class ActivityTypes(str, Enum):
    """Enumeration of activity log table names."""

    FIELD_MISSING = "FIELD_MISSING"
    PRODUCT_NOT_FOUND = "PRODUCT_NOT_FOUND"


class RunTypes(str, Enum):
    """Enumeration of run types."""

    FRESH = "fresh"
    FALLBACK = "fallback"


class ToolTypes(str, Enum):
    """Enumeration of tool types."""

    SCRAPY = "SCRAPY"
    PLAYWRIGHT = "PLAYWRIGHT"
    BEAUTIFULSOUP = "BEAUTIFULSOUP"
    SELENIUM = "SELENIUM"


# Pagination and Category Constants
CATEGORY_ID = 868
PAGE_SIZE = 20
MAX_PRODUCTS_PER_RUN = 100


# Scrapy Selectors
class ScrapySelectors:
    """CSS selectors for Scrapy spider."""

    TOTAL_COUNT_SELECTOR = "div.jsNumberFound::text"
    PRODUCT_LINKS_SELECTOR = "div.product-tuple-image a::attr(href)"
    HIGHLIGHTS_SELECTOR = "div.p-keyfeatures li span.h-content::text"
    NAME_SELECTOR = "h1.pdp-e-i-head::attr(title)"
    PRICE_SELECTOR = "span.payBlkBig::text"
    DISCOUNT_SELECTOR = "span.pdpDiscount span::text"
    RATING_VALUE_SELECTOR = 'span[itemprop="ratingValue"]::text'
    RATING_COUNT_SELECTOR = 'span[itemprop="ratingCount"]::text'
    REVIEW_COUNT_SELECTOR = 'span[itemprop="reviewCount"]::text'
    IMAGE_URL_SELECTOR = "img.cloudzoom::attr(src)"
    DESCRIPTION_SELECTOR = 'div[itemprop="description"]::text'


# beautifulsoup selectors
class BeautifulSoupSelectors:
    """CSS selectors for BeautifulSoup scraper."""

    TOTAL_COUNT_SELECTOR = "div.jsNumberFound"
    PRODUCT_LINKS_SELECTOR = "div.product-tuple-image a"
    HIGHLIGHTS_SELECTOR = "div.p-keyfeatures li span.h-content"
    NAME_SELECTOR = "h1.pdp-e-i-head"
    PRICE_SELECTOR = "span.payBlkBig"
    DISCOUNT_SELECTOR = "span.pdpDiscount span"
    RATING_VALUE_SELECTOR = 'span[itemprop="ratingValue"]'
    RATING_COUNT_SELECTOR = 'span[itemprop="ratingCount"]'
    REVIEW_COUNT_SELECTOR = 'span[itemprop="reviewCount"]'
    IMAGE_URL_SELECTOR = "img.cloudzoom"
    DESCRIPTION_SELECTOR = 'div[itemprop="description"]'


class SeleniumScripts:
    """JavaScript snippets for Selenium scraper."""

    SCROLL_TO_BOTTOM = "window.scrollTo(0, document.body.scrollHeight);"
    GET_SCROLL_HEIGHT = "return document.body.scrollHeight"


class SeleniumSelectors:
    """CSS selectors for Selenium scraper."""

    PAGINATION_SELECTOR = "pagination-txt"
    PRODUCT_LINKS_SELECTOR = "div.product-tuple-image a"
    HIGHLIGHTS_SELECTOR = "div.p-keyfeatures li span.h-content"
    NAME_SELECTOR = "h1.pdp-e-i-head"
    PRICE_SELECTOR = "span.payBlkBig"
    DISCOUNT_SELECTOR = "span.pdpDiscount span"
    RATING_VALUE_SELECTOR = 'span[itemprop="ratingValue"]'
    RATING_COUNT_SELECTOR = 'span[itemprop="ratingCount"]'
    REVIEW_COUNT_SELECTOR = 'span[itemprop="reviewCount"]'
    IMAGE_URL_SELECTOR = "img.cloudzoom"
    DESCRIPTION_SELECTOR = 'div[itemprop="description"]'


class PlaywrightSelectors:
    """CSS selectors for Playwright scraper."""

    PAGINATION_SELECTOR = "pagination-txt"
    PRODUCT_LINKS_SELECTOR = "div.product-tuple-image a"
    HIGHLIGHTS_SELECTOR = "div.p-keyfeatures li span.h-content"
    NAME_SELECTOR = "h1.pdp-e-i-head"
    PRICE_SELECTOR = "span.payBlkBig"
    DISCOUNT_SELECTOR = "span.pdpDiscount span"
    RATING_VALUE_SELECTOR = 'span[itemprop="ratingValue"]'
    RATING_COUNT_SELECTOR = 'span[itemprop="ratingCount"]'
    REVIEW_COUNT_SELECTOR = 'span[itemprop="reviewCount"]'
    IMAGE_URL_SELECTOR = "img.cloudzoom"
    DESCRIPTION_SELECTOR = 'div[itemprop="description"]'


# selenium options
HEADLESS = True
USER_AGENT = (
    "user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
)

# URLs
BASE_SEARCH_URL = "https://www.snapdeal.com/acors/json/product/get/search"
BASE_CATEGORY_URL = "https://www.snapdeal.com/products/mobiles-cables-chargers"


class BatchSizes:
    """Batch sizes for database inserts."""

    PRODUCT_BATCH_SIZE = 10
    ACTIVITY_BATCH_SIZE = 10
    PAGE_AT_A_TIME = 2
