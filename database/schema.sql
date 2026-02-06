-- Snapdeal Web Scraping Comparison Schema
-- Database: PostgreSQL

-- Enable pgcrypto extension for UUID generation
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Enums
CREATE TYPE run_type AS ENUM (
    'fresh',
    'fallback'
);

CREATE TYPE activity_type_enum AS ENUM ('FIELD_MISSING', 'PRODUCT_NOT_FOUND');

CREATE TYPE scraping_tool AS ENUM (
    'BEAUTIFULSOUP',
    'SCRAPY',
    'PLAYWRIGHT',
    'SELENIUM'
);

-- Scraper Runs Table
CREATE TABLE IF NOT EXISTS scraper_runs_metadata (
    id UUID PRIMARY KEY,
    tool_used scraping_tool NOT NULL,
    run_type run_type NOT NULL,
    started_at TIMESTAMP NOT NULL,
    completed_at TIMESTAMP,
    total_attempted INTEGER NOT NULL DEFAULT 0,
    total_succeeded INTEGER NOT NULL DEFAULT 0,
    total_failed INTEGER NOT NULL DEFAULT 0,
    execution_time_seconds NUMERIC,
    items_per_minute NUMERIC
);

-- BeautifulSoup Table
CREATE TABLE IF NOT EXISTS snapdeal_bs4_products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID REFERENCES scraper_runs_metadata (id),
    url TEXT UNIQUE NOT NULL,
    name TEXT,
    price NUMERIC,
    discount_percent INTEGER,
    rating NUMERIC(2, 1),
    rating_count INTEGER,
    review_count INTEGER,
    image_url TEXT,
    highlights JSONB,
    description TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Scrapy Table
CREATE TABLE IF NOT EXISTS snapdeal_scrapy_products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID REFERENCES scraper_runs_metadata (id),
    url TEXT UNIQUE NOT NULL,
    name TEXT,
    price NUMERIC,
    discount_percent INTEGER,
    rating NUMERIC(2, 1),
    rating_count INTEGER,
    review_count INTEGER,
    image_url TEXT,
    highlights JSONB,
    description TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Playwright Table
CREATE TABLE IF NOT EXISTS snapdeal_playwright_products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID REFERENCES scraper_runs_metadata (id),
    url TEXT UNIQUE NOT NULL,
    name TEXT,
    price NUMERIC,
    discount_percent INTEGER,
    rating NUMERIC(2, 1),
    rating_count INTEGER,
    review_count INTEGER,
    image_url TEXT,
    highlights JSONB,
    description TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Selenium Table
CREATE TABLE IF NOT EXISTS snapdeal_selenium_products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID REFERENCES scraper_runs_metadata (id),
    url TEXT UNIQUE NOT NULL,
    name TEXT,
    price NUMERIC,
    discount_percent INTEGER,
    rating NUMERIC(2, 1),
    rating_count INTEGER,
    review_count INTEGER,
    image_url TEXT,
    highlights JSONB,
    description TEXT,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Activity Log Table
CREATE TABLE IF NOT EXISTS activity_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tool_used scraping_tool NOT NULL,
    activity_type activity_type_enum NOT NULL,
    product JSONB,
    product_url TEXT,
    retry_count INTEGER DEFAULT 0,
    human_review_flag BOOLEAN DEFAULT FALSE,
    run_id UUID REFERENCES scraper_runs_metadata (id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_activity_log_retry ON activity_log(product_url, tool_used, retry_count, human_review_flag);
