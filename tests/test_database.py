"""
tests/test_database.py  –  Unit tests for Database and Listing.
"""

import pytest

from realestatelistings import Database, Listing


@pytest.fixture
def db(tmp_path):
    """In-memory-like DuckDB using a temp file."""
    db = Database(db_path=tmp_path / "test.duckdb")
    yield db
    db.close()


def make_listing(**overrides) -> Listing:
    defaults = dict(
        url="https://www.zillow.com/homedetails/123-main-st_12345678",
        source="zillow",
        price=450_000.0,
        address="123 Main St",
        city="Springfield",
        state="IL",
        zip_code="62701",
        bedrooms=3.0,
        bathrooms=2.0,
        sqft=1800.0,
        property_type="house",
        listing_type="for_sale",
    )
    defaults.update(overrides)
    return Listing(**defaults)


class TestListing:
    def test_listing_id_is_deterministic(self):
        a = make_listing()
        b = make_listing()
        assert a.listing_id == b.listing_id

    def test_listing_id_differs_for_different_sources(self):
        a = make_listing(source="zillow")
        b = make_listing(source="redfin")
        assert a.listing_id != b.listing_id

    def test_listing_id_normalises_tracking_params(self):
        a = make_listing(url="https://example.com/listing/1")
        b = make_listing(url="https://example.com/listing/1?utm_source=email")
        assert a.listing_id == b.listing_id

    def test_location_property(self):
        lst = make_listing()
        assert "Springfield" in lst.location
        assert "IL" in lst.location
        assert "62701" in lst.location

    def test_to_dict_has_all_keys(self):
        d = make_listing().to_dict()
        for key in (
            "listing_id",
            "source",
            "url",
            "price",
            "address",
            "city",
            "state",
            "zip_code",
            "scraped_at",
        ):
            assert key in d, f"Missing key: {key}"


class TestDatabase:
    def test_insert_new_listing(self, db):
        lst = make_listing()
        result = db.upsert_listing(lst)
        assert result == "inserted"
        assert db.count() == 1

    def test_duplicate_is_skipped(self, db):
        lst = make_listing()
        db.upsert_listing(lst)
        result = db.upsert_listing(lst)
        assert result == "skipped"
        assert db.count() == 1

    def test_price_change_triggers_update(self, db):
        lst = make_listing(price=400_000)
        db.upsert_listing(lst)

        updated = make_listing(price=420_000)
        result = db.upsert_listing(updated)
        assert result == "updated"
        assert db.count() == 1

        # Confirm price history was recorded
        hist = db.query("SELECT * FROM price_history")
        assert len(hist) == 1
        assert hist.iloc[0]["price"] == 400_000

    def test_upsert_many_returns_counts(self, db):
        listings = [make_listing(url=f"https://example.com/{i}") for i in range(5)]
        counts = db.upsert_many(listings)
        assert counts["inserted"] == 5
        assert counts["skipped"] == 0

    def test_query_returns_dataframe(self, db):
        db.upsert_listing(make_listing())
        df = db.query("SELECT * FROM listings")
        assert len(df) == 1
        assert "listing_id" in df.columns

    def test_scrape_log(self, db):
        log_id = db.log_scrape_start("zillow")
        assert isinstance(log_id, int)
        db.log_scrape_finish(log_id, {"inserted": 10, "updated": 2, "skipped": 1})
        df = db.query("SELECT * FROM scrape_log WHERE id = ?", [log_id])
        assert df.iloc[0]["status"] == "success"
        assert df.iloc[0]["inserted"] == 10

    def test_multiple_sources_independent(self, db):
        z = make_listing(source="zillow")
        r = make_listing(
            source="redfin"
        )  # same URL but different source → different ID
        db.upsert_listing(z)
        db.upsert_listing(r)
        assert db.count() == 2
