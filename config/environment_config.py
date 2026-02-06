import os
from dotenv import load_dotenv
from constants.db_constants import ENV_PATH

load_dotenv(ENV_PATH)


class EnvironmentConfig:
    """Environment configuration for database connection."""

    DB_HOST = os.getenv("DB_HOST")
    DB_PORT = os.getenv("DB_PORT")
    DB_NAME = os.getenv("DB_NAME")
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")

    TEST_DB_NAME = os.getenv("TEST_DB_NAME")
    DEFAULT_DB_NAME = "postgres"

    if not all([DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD]):
        raise ValueError("Database configuration incomplete")
