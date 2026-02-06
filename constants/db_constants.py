"""Database constants and enumerations."""

import os
from enum import Enum

# Define the root directory and .env path
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(ROOT_DIR, "..", ".env")


class TableNames(str, Enum):
    """Enumeration of database table names."""

    BS4_SCRAPED_PRODUCTS = "snapdeal_bs4_products"
    SCRAPY_SCRAPED_PRODUCTS = "snapdeal_scrapy_products"
    PLAYWRIGHT_SCRAPED_PRODUCTS = "snapdeal_playwright_products"
    SELENIUM_SCRAPED_PRODUCTS = "snapdeal_selenium_products"
