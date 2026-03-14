"""
tests/test_scrapers.py  –  Unit tests for scrapers.
"""

from realestatelistings.scrapers import (
    REGISTRY,
    BaseScraper,
    CraigslistScraper,
    RealtorScraper,
    RedfinScraper,
    ZillowScraper,
)


class TestBaseScraper:
    def test_clean_returns_none_for_none(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._clean(None) is None

    def test_clean_returns_stripped_string(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._clean("  hello  ") == "hello"

    def test_clean_returns_none_for_empty_string(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._clean("   ") is None

    def test_parse_price_with_dollar_sign(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._parse_price("$450,000") == 450000.0

    def test_parse_price_with_k_suffix(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._parse_price("$450K") == 450000.0

    def test_parse_price_with_m_suffix(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._parse_price("$1.5M") == 1500000.0

    def test_parse_price_with_no_formatting(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._parse_price("450000") == 450000.0

    def test_parse_price_returns_none_for_invalid(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._parse_price("invalid") is None

    def test_parse_price_returns_none_for_empty(self):
        class TestScraper(BaseScraper):
            pass

        scraper = TestScraper()
        assert scraper._parse_price("") is None


class TestScraperRegistry:
    def test_registry_contains_all_sources(self):
        assert "zillow" in REGISTRY
        assert "realtor" in REGISTRY
        assert "redfin" in REGISTRY
        assert "craigslist" in REGISTRY

    def test_registry_returns_correct_classes(self):
        assert REGISTRY["zillow"] == ZillowScraper
        assert REGISTRY["realtor"] == RealtorScraper
        assert REGISTRY["redfin"] == RedfinScraper
        assert REGISTRY["craigslist"] == CraigslistScraper


class TestZillowScraper:
    def test_default_markets_exist(self):
        scraper = ZillowScraper()
        assert len(scraper.DEFAULT_MARKETS) > 0

    def test_custom_markets(self):
        scraper = ZillowScraper(markets=[("Austin", "TX")])
        assert len(scraper.markets) == 1
        assert scraper.markets[0] == ("Austin", "TX")

    def test_for_rent_listing_type(self):
        scraper = ZillowScraper(listing_type="for_rent")
        assert scraper.listing_type == "for_rent"


class TestCraigslistScraper:
    def test_default_sites_exist(self):
        scraper = CraigslistScraper()
        assert len(scraper.sites) > 0

    def test_custom_sites(self):
        scraper = CraigslistScraper(sites={"austin": ("Austin", "TX")})
        assert len(scraper.sites) == 1

    def test_category_mapping_for_sale(self):
        scraper = CraigslistScraper(listing_type="for_sale")
        assert scraper.category == "reo"

    def test_category_mapping_for_rent(self):
        scraper = CraigslistScraper(listing_type="for_rent")
        assert scraper.category == "apa"


class TestRedfinScraper:
    def test_default_regions_exist(self):
        scraper = RedfinScraper()
        assert len(scraper.regions) > 0


class TestRealtorScraper:
    def test_default_states(self):
        scraper = RealtorScraper()
        assert len(scraper.DEFAULT_STATES) > 0

    def test_custom_states(self):
        scraper = RealtorScraper(states=["NY", "CA"])
        assert scraper.states == ["NY", "CA"]
