"""Database constants and enumerations."""

import os
from enum import Enum

# Define the root directory and .env path
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(ROOT_DIR, "..", ".env")


class TableNames(str, Enum):
    """Enumeration of database table names."""

    PRODUCTS = "products"
    PRODUCT_DESCRIPTIONS = "product_descriptions"
    SCRAPER_RUNS_METADATA = "scraper_runs_metadata"
    ACTIVITY_LOG = "activity_log"
    CHANGE_PREFERENCE_LOG = "change_preference_log"
    USERS = "users"
