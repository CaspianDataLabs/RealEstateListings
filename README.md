# realestate_scraper

A Python package that scrapes real estate listings from across the US and persists key data to a **DuckDB** database, with robust duplicate prevention.

## Supported Sources

| Source | Coverage | Method |
|--------|----------|--------|
| **Zillow** | 10 major US metros | Next.js JSON embedded in HTML |
| **Realtor.com** | All 50 states | Next.js JSON + JSON-LD fallback |
| **Craigslist** | 12 cities | RSS feeds |
| **Redfin** | 10 major metros | Stingray JSON API |

## Installation

```bash
pip install -e .
```

## Quick Start

### Python API

```python
from realestate_scraper import Scraper

# Create scraper (creates/opens listings.duckdb automatically)
with Scraper(db_path="listings.duckdb", delay=2.0, max_pages=3) as s:

    # Run specific sources
    s.run(sources=["zillow", "craigslist"])

    # Or run all sources
    s.run()

    # Query results as a pandas DataFrame
    df = s.query("""
        SELECT source, city, state, price, bedrooms, bathrooms, sqft, url
        FROM listings
        WHERE state = 'CA' AND price < 1000000
        ORDER BY price ASC
        LIMIT 20
    """)
    print(df)

    # Print aggregate stats
    s.stats()
```

### CLI

```bash
# Scrape all sources
realestate-scraper run

# Scrape specific sources only
realestate-scraper run --sources zillow --sources craigslist --db my.duckdb

# Custom delay and page limit
realestate-scraper run --delay 2.5 --max-pages 10

# View stats
realestate-scraper stats --db my.duckdb

# Run arbitrary SQL
realestate-scraper query --sql "SELECT state, COUNT(*) FROM listings GROUP BY state"
```

## Database Schema

### `listings` (primary table)

| Column | Type | Notes |
|--------|------|-------|
| `listing_id` | `VARCHAR PK` | SHA-256 of `source::normalised_url` – prevents duplicates |
| `source` | `VARCHAR` | zillow / realtor / craigslist / redfin |
| `url` | `VARCHAR` | Link to the listing |
| `price` | `DOUBLE` | USD; NULL if undisclosed |
| `address` | `VARCHAR` | Street address |
| `city` | `VARCHAR` | |
| `state` | `VARCHAR(2)` | 2-letter state code |
| `zip_code` | `VARCHAR` | |
| `bedrooms` | `DOUBLE` | |
| `bathrooms` | `DOUBLE` | |
| `sqft` | `DOUBLE` | |
| `property_type` | `VARCHAR` | house / condo / apartment / land … |
| `listing_type` | `VARCHAR` | for_sale / for_rent |
| `description` | `VARCHAR` | |
| `image_url` | `VARCHAR` | |
| `scraped_at` | `TIMESTAMP` | UTC |

### `price_history`
Records old price whenever a listing's price changes on re-scrape.

### `scrape_log`
Audit trail for each scrape run (source, start/end time, inserted/updated/skipped/errors, status).

## Duplicate Prevention

Duplicate prevention is implemented at multiple levels:

1. **Deterministic ID** – `listing_id` = `SHA-256(source + normalised_url)`.  Re-scraping the same URL always produces the same ID.
2. **URL normalisation** – tracking parameters (`utm_*`, `ref=`, `source=`) are stripped before hashing.
3. **Upsert logic** – `INSERT` only for new IDs; price changes trigger an `UPDATE` + `price_history` entry; identical records are `SKIP`ped.
4. **PRIMARY KEY constraint** – DuckDB enforces uniqueness at the database level.

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```

## Configuration

Pass scraper-specific kwargs via `scraper_kwargs`:

```python
s.run(
    sources=["zillow"],
    scraper_kwargs={
        "zillow": {
            "listing_type": "for_rent",
            "markets": [("Austin", "TX"), ("Nashville", "TN")],
            "max_pages": 5,
        }
    }
)
```

## Legal & Ethical Notes

- Respect each site's `robots.txt` and Terms of Service.
- Use a polite delay (`--delay 2.0` or higher in production).
- Consider using a residential proxy pool for large-scale scraping.
- For commercial use, prefer official APIs (Zillow Bridge, Realtor.com Partner API).
