### Scrapy Scraper Stats

- **Total Requests**: 86 (all GET, including 1 for robots.txt)
- **Successful Responses**: 86 (100% 200 OK)
- **Items Scraped**: 80
- **Duplicates Filtered**: 1
- **Elapsed Time**: 106.06 seconds (~1.77 minutes)
- **Items per Minute**: 45.28
- **Responses per Minute**: 48.68
- **Memory Usage**: Startup 69MB, Max 123MB

### BeautifulSoup Scraper Stats

- **Total Products Scraped**: 97
- **Total Activities Logged**: 3
- **Elapsed Time**: 12.17 seconds
- **Batch Inserts**: 10 batches of 10 products + 1 batch of 7 products (97 total)
- **Activity Inserts**: 3 batches of 1 activity log each

### Selenium Scraper Stats

- **Total Products Scraped**: 100
- **Product Links Collected**: 100
- **Successful Extractions**: 100 (100% success rate)
- **Elapsed Time**: 351.09 seconds (~5.85 minutes)
- **Items per Minute**: 17.09
- **Average Time per Product**: ~3.51 seconds
- **Pipeline Processing**: 10 batches of 10 products each (incremental)
- **Activities Logged**: 0
- **Existing URLs Skipped**: 0

### Playwright Scraper Stats

- **Total Products Scraped**: 100
- **Product Links Collected**: 100
- **Successful Extractions**: 100 (100% success rate)
- **Elapsed Time**: 984.11 seconds (~16.40 minutes)
- **Items per Minute**: 6.10
- **Average Time per Product**: ~9.84 seconds
- **Pipeline Processing**: 10 batches of 10 products each (incremental)
- **Activities Logged**: 0
- **Existing URLs Skipped**: 0

### Performance Comparison

| Metric           | Scrapy  | BeautifulSoup | Selenium | Playwright |
| ---------------- | ------- | ------------- | -------- | ---------- |
| Products Scraped | 80      | 97            | 100      | 100        |
| Total Time       | 106.06s | 12.17s        | 351.09s  | 984.11s    |
| Items/Minute     | 45.28   | 478.38        | 17.09    | 6.10       |
| Success Rate     | 100%    | 100%          | 100%     | 100%       |
| Speed Ranking    | 2nd     | 1st           | 3rd      | 4th        |

**Key Observations:**

- BeautifulSoup is the fastest (~12s) due to threading and efficient HTML parsing
- Playwright is the slowest (~16 minutes) due to `domcontentloaded` wait state and browser overhead
- Selenium is faster than Playwright (~6 minutes) but still slower than Scrapy
- Scrapy falls in the middle (~1.77 minutes) with good reliability
- All scrapers achieved 100% success rates and now use incremental batch processing
- Playwright's `domcontentloaded` wait ensures complete page loading but significantly impacts performance
- All scrapers now flush data in batches of 10 products incrementally during scraping
