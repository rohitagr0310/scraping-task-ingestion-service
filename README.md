# Web Scraping Frameworks Comparison

This project is a comparative study of four Python-based web scraping frameworks:

- BeautifulSoup
- Scrapy
- Playwright
- Selenium

The objective is to understand the **capabilities, limitations, performance characteristics, and appropriate use cases** of each tool by scraping the **same dataset** from Snapdeal under controlled and ethical constraints.

This project focuses on **tool comparison and learning**, not large-scale crawling or schema optimization.

## Target Website

- **Website:** Snapdeal
- **Category Page:**  
  https://www.snapdeal.com/products/mobiles-cables-chargers?sort=plrty

Snapdeal was selected because:

- Category and product pages are allowed by `robots.txt`
- Both pagination-based and infinite-scroll discovery mechanisms exist
- Product detail pages are accessible without authentication

## Design Principles

### Baseline Consistency (Approved)

- Same category
- Same number of products
- Same product URLs
- Same fields extracted
- Same database schema

The **discovery mechanism may differ** based on tool capability, but the **final dataset remains identical** across all tools.

## Dataset

- **Target product count:** 100
- All tools scrape the same set of products

### Fields Extracted

- Product URL
- Product Name
- Price
- Discount Percentage
- Rating
- Rating Count
- Review Count
- Primary Image URL
- Highlights (JSON)
- Description
- Scraped At
- Scrape Duration (ms)

## Database

- **Database:** PostgreSQL
- **Product Tables (one per tool):**
  - `snapdeal_bs4_products`
  - `snapdeal_scrapy_products`
  - `snapdeal_playwright_products`
  - `snapdeal_selenium_products`
- **Metadata Tables:**
  - `scraper_runs_metadata`: Execution tracking and statistics
  - `activity_log`: Failed scrape logging and retry management

All product tables share the same schema.  
Data redundancy is intentional to isolate tool behavior and simplify benchmarking.

## Retry Mechanism and Fallback Mode

This project includes a robust retry mechanism to handle failed scrapes across multiple runs, with built-in human intervention flagging.

### Run Metadata Tracking

Each scraper execution is tracked with comprehensive metadata stored in the `scraper_runs_metadata` table:

- **Run ID**: Unique UUID for each execution
- **Tool Used**: BS4, Scrapy, Playwright, or Selenium
- **Run Type**: "fresh" or "fallback"
- **Timestamps**: Start and completion times
- **Statistics**: Total attempted, succeeded, failed products
- **Performance**: Execution time in seconds and items per minute

### Activity Logging

Failed scrapes are logged in the `activity_log` table with:

- **Activity Type**: `PRODUCT_NOT_FOUND` (page not accessible) or `FIELD_MISSING` (partial data)
- **Retry Count**: Number of retry attempts (starts at 0)
- **Human Review Flag**: Set to `true` after 3 failed retries
- **Product URL**: The URL that failed
- **Run ID**: Links to the run that logged the failure

### Fresh vs Fallback Runs

- **Fresh Runs** (default):
  - Scrape new products not previously attempted or failed.
  - Log failures as new activity entries.
  - Avoid URLs already in product tables or activity logs.

- **Fallback Runs** (`--fallback` flag):
  - Retry URLs from `activity_log` where `retry_count < 3` and `human_review_flag = false`.
  - On success: Insert product and delete the activity log entry.
  - On failure: Increment `retry_count`; set `human_review_flag = true` if `retry_count >= 3`.
  - Do not create new activity logs for failures (only update existing ones).

### Usage

- **Fresh Scrape** (BeautifulSoup example):

  ```bash
  cd beautifulsoup_scraper
  python run.py
  ```

- **Fallback Retry** (BeautifulSoup example):
  ```bash
  cd beautifulsoup_scraper
  python run.py --fallback
  ```

The same `--fallback` flag applies to Selenium and Playwright scrapers.

### Human Intervention

After 3 failed retry attempts for a URL, the `human_review_flag` is set to `true`, indicating the URL requires manual review or exclusion from future retries.

## Project Structure

```text
snapdeal-webscrapping-comparisons/
│
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── stats.md
├── .python-version
│
├── database/
│   ├── schema.sql
│   └── db.py
│
├── constants/
│   ├── constants.py
│   └── db_constants.py
│
├── utility/
│   ├── logging_utils.py
│   └── time_utils.py
│
├── scrapy_scraper/
│   ├── scrapy_scraper/
│   │   ├── spiders/
│   │   ├── items.py
│   │   ├── pipelines.py
│   │   └── settings.py
│   └── run.py
│
├── beautifulsoup_scraper/
│   ├── pipeline.py
│   ├── scraper.py
│   └── run.py
│
├── selenium_scraper/
│   ├── pipeline.py
│   ├── scraper.py
│   └── run.py
│
├── playwright_scraper/
│   ├── pipeline.py
│   ├── scraper.py
│   └── run.py
```

## Testing Strategy

This project employs a comprehensive testing strategy to ensure reliability, correctness, and performance across all scraping tools. Tests are organized by tool and type for clarity and maintainability.

### Test Organization

Tests are located in the `tests/` directory, structured as follows:

```
tests/
├── __init__.py                    # Test package initializer
├── conftest.py                    # Shared test fixtures (e.g., test database setup)
├── test_logging_and_timing.py    # Utility function tests
├── tests_bs4/
│   ├── test_bs4_run_flow.py       # End-to-end run flow tests
│   ├── test_bs4_scraper.py        # Parsing and scraping logic tests
│   └── test_bs4_pipeline_db_mock.py # Pipeline DB interaction tests
├── tests_playwright/
│   ├── test_playwright_parsing.py # Parsing tests
│   └── test_playwright_pipeline_db_mock.py # Pipeline tests
│   ├── test_playwright_run_flow.py       # End-to-end run flow tests
├── tests_scrapy/
│   ├── test_scrapy_parsing.py     # Parsing tests
│   └── test_scrapy_pipeline_db_mock.py # Pipeline tests
├── tests_selenium/
│   ├── test_selenium_parsing.py   # Parsing tests
│   └── test_selenium_pipeline_db_mock.py # Pipeline tests
│   ├── test_selenium_run_flow.py       # End-to-end run flow tests
├── fixtures/
│   ├── product_full.html      # Full product page HTML fixture
│   ├── product_missing_price.html   # Product page missing price fixture
│   ├── product_missing_rating.html   # Product page missing rating fixture
```

### Types of Tests

1. **Parsing Tests**: Validate HTML parsing and data extraction logic for each tool. These use mocked HTML fixtures to test field extraction without network calls.

2. **Pipeline Tests**: Test database interactions, including bulk inserts, activity logging, and retry logic. Use an isolated test database to verify real DB operations.

3. **Run Flow Tests**: End-to-end tests simulating complete scraper runs (fresh and fallback modes). Validate the full pipeline from URL discovery to DB insertion.

4. **Utility Tests**: Test shared utilities like logging and timing functions.

### Testing Tools and Frameworks

- **pytest**: Test runner with fixtures for setup/teardown.
- **pytest-cov**: Code coverage reporting.
- **Isolated Test Database**: Each test suite uses a fresh PostgreSQL database instance to avoid interference.
- **Monkeypatching**: Mocks external dependencies (e.g., network requests, browser interactions) for controlled testing.

### Running Tests

1. Ensure the virtual environment is activated and dependencies are installed:

   ```bash
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. Run all tests:

   ```bash
   pytest
   ```

3. Run tests for a specific tool:

   ```bash
   pytest tests/tests_bs4/          # BeautifulSoup tests
   pytest tests/tests_scrapy/       # Scrapy tests
   pytest tests/tests_playwright/   # Playwright tests
   pytest tests/tests_selenium/     # Selenium tests
   ```

### Test Database

Tests use an isolated PostgreSQL database created per test session. The `conftest.py` fixture:

- Creates a test database with the same schema as production.
- Provides a `DatabaseUtils` instance connected to the test DB.
- Cleans up the database after each test.

This ensures tests run against real DB operations without affecting production data.

### Test Run

```bash
============================================================ tests coverage =============================================================
___________________________________________ coverage: platform darwin, python 3.13.9-final-0 ____________________________________________

Name                                                            Stmts   Miss  Cover
-----------------------------------------------------------------------------------
beautifulsoup_scraper/pipeline.py                                  93     14    85%
beautifulsoup_scraper/run.py                                      107     48    55%
beautifulsoup_scraper/scraper.py                                  189    113    40%
config/environment_config.py                                       14      1    93%
constants/constants.py                                             74      0   100%
constants/db_constants.py                                           9      0   100%
database/__init__.py                                                2      0   100%
database/db.py                                                    121     33    73%
playwright_scrapper/pipeline.py                                   102     20    80%
playwright_scrapper/run.py                                        104     75    28%
playwright_scrapper/scraper.py                                    143     66    54%
scrapy_scraper/scrapy_scraper/__init__.py                           0      0   100%
scrapy_scraper/scrapy_scraper/pipelines.py                         99     25    75%
scrapy_scraper/scrapy_scraper/spiders/__init__.py                   0      0   100%
scrapy_scraper/scrapy_scraper/spiders/category_page_spider.py     211     96    55%
selenium_scrapper/pipeline.py                                     102     20    80%
selenium_scrapper/run.py                                          107     44    59%
selenium_scrapper/scraper.py                                      139     55    60%
tests/__init__.py                                                   0      0   100%
tests/conftest.py                                                  49      0   100%
tests/test_logging_and_timing.py                                   20      0   100%
tests/tests_bs4/test_bs4_pipeline_db_mock.py                       25      0   100%
tests/tests_bs4/test_bs4_run_flow.py                               60      0   100%
tests/tests_bs4/test_bs4_scraper.py                                31      0   100%
tests/tests_playwright/test_playwright_parsing.py                  71      0   100%
tests/tests_playwright/test_playwright_pipeline_db_mock.py         26      0   100%
tests/tests_playwright/test_playwright_run_flow.py                 59      0   100%
tests/tests_scrapy/test_scrapy_parsing.py                          31      0   100%
tests/tests_scrapy/test_scrapy_pipeline_db_mock.py                 25      0   100%
tests/tests_selenium/test_selenium_parsing.py                      58      0   100%
tests/tests_selenium/test_selenium_pipeline_db_mock.py             25      0   100%
tests/tests_selenium/test_selenium_run_flow.py                     59      0   100%
utility/logging_utils.py                                           22      0   100%
utility/time_utils.py                                              23      0   100%
-----------------------------------------------------------------------------------
TOTAL                                                            2200    610    72%
========================================================== 21 passed in 12.29s ==========================================================
```

### Setup and Usage Instructions

1. Clone the repository:

   ```bash
   git clone https://github.com/rohitagarwal-gkmit/snapdeal-webscrapping-comparisons.git
   ```

2. Navigate to the project directory:

   ```bash
   cd snapdeal-webscrapping-comparisons
   ```

3. Install the required dependencies:

   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

4. Set up the PostgreSQL database using the provided schema:

   ```bash
   psql postgres
   ```

   ```sql
   CREATE USER scraping_user WITH PASSWORD 'scraping_password';
   CREATE DATABASE scraping_tasks_db;
   GRANT ALL PRIVILEGES ON DATABASE scraping_tasks_db TO scraping_user;
   GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO scraping_user;
   ```

   exit psql:

   ```psql
   \q
   ```

   ```bash
   psql -U scraping_user -d scraping_tasks_db -f database/schema.sql
   ```

5. Configure environment variables by copying `.env.example` to `.env` and updating the values.

6. Run each scraper individually by navigating to its directory and executing the `run.py` script:
   - for BeautifulSoup:

   ```bash
   cd beautifulsoup_scraper
   python run.py                    # Fresh scrape
   python run.py --fallback         # Retry failed products
   ```

   - for Scrapy:

   ```bash
   cd scrapy_scraper
   python run.py                    # Fresh scrape
   python run.py --fallback         # Retry failed products
   ```

   - for Selenium:

   ```bash
   cd selenium_scraper
   python run.py                    # Fresh scrape
   python run.py --fallback         # Retry failed products
   ```

   - for Playwright:

   ```bash
   cd playwright_scraper
   playwright install
   python run.py                    # Fresh scrape
   python run.py --fallback         # Retry failed products
   ```
