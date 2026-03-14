"""
database.py  –  DuckDB persistence layer with duplicate prevention.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

import duckdb

from .models.listing import Listing

logger = logging.getLogger(__name__)

# ── DDL ───────────────────────────────────────────────────────────────────────

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS listings (
    listing_id    VARCHAR PRIMARY KEY,   -- SHA-256 of source::normalised_url
    source        VARCHAR NOT NULL,
    url           VARCHAR NOT NULL,
    price         DOUBLE,               -- NULL when price is not disclosed
    address       VARCHAR NOT NULL,
    city          VARCHAR NOT NULL,
    state         VARCHAR(2) NOT NULL,
    zip_code      VARCHAR,
    bedrooms      DOUBLE,
    bathrooms     DOUBLE,
    sqft          DOUBLE,
    property_type VARCHAR,
    listing_type  VARCHAR,
    description   VARCHAR,
    image_url     VARCHAR,
    scraped_at    TIMESTAMP NOT NULL
);
"""

CREATE_PRICE_HISTORY_SQL = """
CREATE TABLE IF NOT EXISTS price_history (
    id            INTEGER PRIMARY KEY,
    listing_id    VARCHAR NOT NULL,
    price         DOUBLE,
    recorded_at   TIMESTAMP NOT NULL
);

CREATE SEQUENCE IF NOT EXISTS price_history_seq START 1;
"""

CREATE_SCRAPE_LOG_SQL = """
CREATE TABLE IF NOT EXISTS scrape_log (
    id          INTEGER PRIMARY KEY,
    source      VARCHAR NOT NULL,
    started_at  TIMESTAMP NOT NULL,
    finished_at TIMESTAMP,
    inserted    INTEGER DEFAULT 0,
    updated     INTEGER DEFAULT 0,
    skipped     INTEGER DEFAULT 0,
    errors      INTEGER DEFAULT 0,
    status      VARCHAR DEFAULT 'running'   -- running | success | failed
);

CREATE SEQUENCE IF NOT EXISTS scrape_log_seq START 1;
"""

# ── Indexes ───────────────────────────────────────────────────────────────────
CREATE_INDEXES_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_listings_source  ON listings(source);",
    "CREATE INDEX IF NOT EXISTS idx_listings_state   ON listings(state);",
    "CREATE INDEX IF NOT EXISTS idx_listings_city    ON listings(city);",
    "CREATE INDEX IF NOT EXISTS idx_listings_price   ON listings(price);",
    "CREATE INDEX IF NOT EXISTS idx_listings_scraped ON listings(scraped_at);",
    "CREATE INDEX IF NOT EXISTS idx_ph_listing_id    ON price_history(listing_id);",
]


class Database:
    """Thin wrapper around DuckDB for real estate listings."""

    def __init__(self, db_path: str | Path = "listings.duckdb") -> None:
        self.db_path = Path(db_path)
        self._conn: duckdb.DuckDBPyConnection = duckdb.connect(str(self.db_path))
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(CREATE_TABLE_SQL)
        self._conn.execute(CREATE_PRICE_HISTORY_SQL)
        self._conn.execute(CREATE_SCRAPE_LOG_SQL)
        for idx_sql in CREATE_INDEXES_SQL:
            self._conn.execute(idx_sql)
        self._conn.commit()
        logger.debug("Schema initialised")

    # ── upsert ────────────────────────────────────────────────────────────────

    def upsert_listing(self, listing: Listing) -> str:
        """
        Insert or update a listing.

        Returns
        -------
        "inserted"  – new row was added
        "updated"   – existing row's price / details were refreshed
        "skipped"   – row is identical to what's already stored
        """
        existing = self._conn.execute(
            "SELECT price FROM listings WHERE listing_id = ?",
            [listing.listing_id],
        ).fetchone()

        if existing is None:
            self._insert(listing)
            return "inserted"

        old_price = existing[0]
        if old_price != listing.price:
            # Record price change before updating
            # Need to delete price history first due to FK constraint in DuckDB
            self._conn.execute(
                "DELETE FROM price_history WHERE listing_id = ?",
                [listing.listing_id],
            )
            self._record_price_history(listing.listing_id, old_price)
            self._update(listing)
            return "updated"

        return "skipped"

    def upsert_many(self, listings: List[Listing]) -> dict:
        """Bulk upsert.  Returns summary counts."""
        counts = {"inserted": 0, "updated": 0, "skipped": 0}
        for lst in listings:
            result = self.upsert_listing(lst)
            counts[result] += 1
        self._conn.commit()
        return counts

    # ── private helpers ───────────────────────────────────────────────────────

    def _insert(self, listing: Listing) -> None:
        d = listing.to_dict()
        self._conn.execute(
            """
            INSERT INTO listings
                (listing_id, source, url, price, address, city, state, zip_code,
                 bedrooms, bathrooms, sqft, property_type, listing_type,
                 description, image_url, scraped_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            [
                d["listing_id"],
                d["source"],
                d["url"],
                d["price"],
                d["address"],
                d["city"],
                d["state"],
                d["zip_code"],
                d["bedrooms"],
                d["bathrooms"],
                d["sqft"],
                d["property_type"],
                d["listing_type"],
                d["description"],
                d["image_url"],
                d["scraped_at"],
            ],
        )

    def _update(self, listing: Listing) -> None:
        d = listing.to_dict()
        self._conn.execute(
            """
            UPDATE listings SET
                price         = ?,
                address       = ?,
                bedrooms      = ?,
                bathrooms     = ?,
                sqft          = ?,
                property_type = ?,
                listing_type  = ?,
                description   = ?,
                image_url     = ?,
                scraped_at    = ?
            WHERE listing_id  = ?
            """,
            [
                d["price"],
                d["address"],
                d["bedrooms"],
                d["bathrooms"],
                d["sqft"],
                d["property_type"],
                d["listing_type"],
                d["description"],
                d["image_url"],
                d["scraped_at"],
                d["listing_id"],
            ],
        )

    def _record_price_history(
        self, listing_id: str, old_price: Optional[float]
    ) -> None:
        from datetime import datetime

        self._conn.execute(
            """
            INSERT INTO price_history (id, listing_id, price, recorded_at)
            VALUES (nextval('price_history_seq'), ?, ?, ?)
            """,
            [listing_id, old_price, datetime.utcnow().isoformat()],
        )

    # ── scrape log ────────────────────────────────────────────────────────────

    def log_scrape_start(self, source: str) -> int:
        from datetime import datetime

        row = self._conn.execute(
            """
            INSERT INTO scrape_log (id, source, started_at)
            VALUES (nextval('scrape_log_seq'), ?, ?)
            RETURNING id
            """,
            [source, datetime.utcnow().isoformat()],
        ).fetchone()
        self._conn.commit()
        assert row is not None, "Expected a row from INSERT...RETURNING"
        return row[0]

    def log_scrape_finish(
        self, log_id: int, counts: dict, status: str = "success"
    ) -> None:
        from datetime import datetime

        self._conn.execute(
            """
            UPDATE scrape_log SET
                finished_at = ?,
                inserted    = ?,
                updated     = ?,
                skipped     = ?,
                errors      = ?,
                status      = ?
            WHERE id = ?
            """,
            [
                datetime.utcnow().isoformat(),
                counts.get("inserted", 0),
                counts.get("updated", 0),
                counts.get("skipped", 0),
                counts.get("errors", 0),
                status,
                log_id,
            ],
        )
        self._conn.commit()

    # ── query helpers ─────────────────────────────────────────────────────────

    def query(self, sql: str, params: Optional[list] = None):
        """Execute arbitrary SQL and return a pandas DataFrame."""
        if params:
            return self._conn.execute(sql, params).df()
        return self._conn.execute(sql).df()

    def count(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM listings").fetchone()
        assert row is not None
        return row[0]

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            logger.info("DuckDB connection closed")

    # ── context manager ───────────────────────────────────────────────────────

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
