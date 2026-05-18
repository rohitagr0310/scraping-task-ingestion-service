-- Snapdeal Web Scraping Comparison Schema
-- Database: PostgreSQL
-- Enable pgcrypto extension for UUID generation
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Enums
CREATE TYPE run_type AS ENUM ('fresh', 'fallback');

CREATE TYPE activity_type_enum AS ENUM ('FIELD_MISSING', 'PRODUCT_NOT_FOUND');

CREATE TYPE scraping_tool AS ENUM (
    'BEAUTIFULSOUP',
    'SCRAPY',
    'PLAYWRIGHT',
    'SELENIUM'
);

CREATE TYPE user_role AS ENUM ('admin', 'user');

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
    items_per_minute NUMERIC,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP
);

-- Products Table
CREATE TABLE IF NOT EXISTS products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    url TEXT UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP
);

-- Users Table
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role user_role NOT NULL DEFAULT 'user',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP
);

-- Product Descriptions Table
CREATE TABLE IF NOT EXISTS product_descriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID REFERENCES products(id) NOT NULL,
    tool_used scraping_tool NOT NULL,
    run_id UUID REFERENCES scraper_runs_metadata(id),
    name TEXT,
    price NUMERIC,
    discount_percent INTEGER,
    rating NUMERIC(2, 1),
    rating_count INTEGER,
    review_count INTEGER,
    image_url TEXT,
    highlights JSONB,
    description TEXT,
    is_preferred BOOLEAN DEFAULT FALSE NOT NULL,
    scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP,
    UNIQUE (product_id, tool_used)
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
    run_id UUID REFERENCES scraper_runs_metadata(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP
);

-- Change Preference Log Table
CREATE TABLE IF NOT EXISTS change_preference_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID REFERENCES products(id) NOT NULL,
    old_preferred_tool scraping_tool,
    new_preferred_tool scraping_tool NOT NULL,
    changed_by UUID REFERENCES users(id),
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    deleted_at TIMESTAMP
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_activity_log_retry ON activity_log(
    product_url,
    tool_used,
    retry_count,
    human_review_flag
);

CREATE INDEX IF NOT EXISTS idx_product_descriptions_preferred ON product_descriptions(product_id, is_preferred);