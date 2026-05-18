import psycopg2
from psycopg2 import sql
from pathlib import Path
import pytest

from config.environment_config import EnvironmentConfig


@pytest.fixture
def load_fixture_html():
    def _load(name: str) -> str:
        p = Path(__file__).parent / "fixtures" / name
        return p.read_text(encoding="utf-8")

    return _load


@pytest.fixture
def bs4_scraper():
    # Local import to avoid importing in tests that don't need it
    from beautifulsoup_scraper.scraper import BeautifulSoupScraper

    return BeautifulSoupScraper(run_id="test-run")


@pytest.fixture(scope="function")
def test_db():
    """
    Create a real PostgreSQL test database for E2E testing.

    This fixture:
    1. Creates a new test database (snapdeal_test_db)
    2. Runs schema.sql to set up tables
    3. Yields Database instance to tests
    4. Drops the test database after test completes

    Uses your existing schema.sql and Database class - no rewriting!
    """

    # Test database name
    test_db_name = EnvironmentConfig.TEST_DB_NAME

    # Connect to postgres database to create test database
    conn = psycopg2.connect(
        host=EnvironmentConfig.DB_HOST,
        database=EnvironmentConfig.DEFAULT_DB_NAME,
        user=EnvironmentConfig.DB_USER,
        password=EnvironmentConfig.DB_PASSWORD,
        port=EnvironmentConfig.DB_PORT,
    )
    conn.autocommit = True
    cursor = conn.cursor()

    # Drop test database if exists (cleanup from previous failed tests)
    cursor.execute(
        sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(test_db_name))
    )

    # Create test database
    cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(test_db_name)))

    cursor.close()
    conn.close()

    # Now connect to test database and run schema
    test_conn = psycopg2.connect(
        host=EnvironmentConfig.DB_HOST,
        database=test_db_name,
        user=EnvironmentConfig.DB_USER,
        password=EnvironmentConfig.DB_PASSWORD,
        port=EnvironmentConfig.DB_PORT,
    )

    # Read and execute schema.sql
    schema_path = Path(__file__).parent.parent / "database" / "schema.sql"
    with open(schema_path, "r") as f:
        schema_sql = f.read()

    cursor = test_conn.cursor()
    cursor.execute(schema_sql)
    test_conn.commit()
    cursor.close()
    test_conn.close()

    # Create Database instance pointing to test database
    # We'll temporarily modify the DB_NAME in EnvironmentConfig
    original_db_name = EnvironmentConfig.DB_NAME
    EnvironmentConfig.DB_NAME = test_db_name

    try:
        from database.db import DatabaseUtils

        db = DatabaseUtils()
        yield db

        # Cleanup: close database connection
        db.close_connection()
    finally:
        # Restore original DB name
        EnvironmentConfig.DB_NAME = original_db_name

        # Drop test database
        conn = psycopg2.connect(
            host=EnvironmentConfig.DB_HOST,
            database=EnvironmentConfig.DEFAULT_DB_NAME,
            user=EnvironmentConfig.DB_USER,
            password=EnvironmentConfig.DB_PASSWORD,
            port=EnvironmentConfig.DB_PORT,
        )
        conn.autocommit = True
        cursor = conn.cursor()

        # Terminate connections to test database
        cursor.execute(
            """
            SELECT pg_terminate_backend(pg_stat_activity.pid)
            FROM pg_stat_activity
            WHERE pg_stat_activity.datname = %s
            AND pid <> pg_backend_pid()
        """,
            (test_db_name,),
        )

        # Drop test database
        cursor.execute(
            sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(test_db_name))
        )

        cursor.close()
        conn.close()
