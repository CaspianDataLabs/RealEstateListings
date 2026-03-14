"""
scrapers/craigslist.py  –  Scraper for Craigslist housing listings.

Craigslist returns JSON-LD data embedded in the HTML. We use Playwright
to fetch the page and extract listings from the JSON-LD script.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Iterator, Optional

from bs4 import BeautifulSoup

from .base import BaseScraper
from ..models.listing import Listing

logger = logging.getLogger(__name__)

CRAIGSLIST_SITES = {
    "newyork": ("New York", "NY"),
    "losangeles": ("Los Angeles", "CA"),
    "chicago": ("Chicago", "IL"),
    "houston": ("Houston", "TX"),
    "phoenix": ("Phoenix", "AZ"),
    "seattle": ("Seattle", "WA"),
    "denver": ("Denver", "CO"),
    "atlanta": ("Atlanta", "GA"),
    "miami": ("Miami", "FL"),
    "boston": ("Boston", "MA"),
    "portland": ("Portland", "OR"),
    "austin": ("Austin", "TX"),
}

CATEGORIES = {
    "for_sale": "reo",
    "for_rent": "apa",
}


class CraigslistScraper(BaseScraper):
    """Scrapes housing listings from Craigslist using JSON-LD data."""

    source = "craigslist"
    use_playwright = True

    def __init__(
        self,
        sites: Optional[dict] = None,
        listing_type: str = "for_sale",
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.sites = sites or CRAIGSLIST_SITES
        self.listing_type = listing_type
        self.category = CATEGORIES.get(listing_type, "reo")

    def scrape(self) -> Iterator[Listing]:
        for subdomain, (city, state) in self.sites.items():
            logger.info("[craigslist] Scraping %s, %s", city, state)
            yield from self._scrape_site(subdomain, city, state)

    def _scrape_site(self, subdomain: str, city: str, state: str) -> Iterator[Listing]:
        search_url = f"https://{subdomain}.craigslist.org/search/{self.category}"

        for page_offset in range(0, self.max_pages * 25, 25):
            url = f"{search_url}?s={page_offset}"
            try:
                if self._use_playwright:
                    html = self._get_playwright(url)
                else:
                    resp = self._get(url)
                    html = resp.text
            except Exception as exc:
                logger.warning(
                    "[craigslist] Failed at offset %d for %s: %s",
                    page_offset,
                    subdomain,
                    exc,
                )
                break

            items = self._parse_html(html, city, state)
            if not items:
                break
            yield from items

    def _parse_html(self, html: str, city: str, state: str) -> list:
        results: list = []
        soup = BeautifulSoup(html, "lxml")

        script = soup.find("script", {"id": "ld_searchpage_results"})
        if not script or not script.string:
            logger.debug("[craigslist] No JSON-LD data found")
            return results

        try:
            data = json.loads(script.string)
            items = data.get("itemListElement", [])
        except json.JSONDecodeError as exc:
            logger.warning("[craigslist] JSON parse error: %s", exc)
            return results

        for item_data in items:
            try:
                listing = item_data.get("item", {})
                if not listing:
                    continue

                name = listing.get("name", "")
                address = listing.get("address", {})
                addr_locality = address.get("addressLocality", city)
                addr_region = address.get("addressRegion", state)
                postal_code = address.get("postalCode")

                price = self._extract_price_from_name(name)

                results.append(
                    Listing(
                        url="https://craigslist.org",
                        source=self.source,
                        price=price,
                        address=name[:80] if name else "Address not listed",
                        city=addr_locality or city,
                        state=(addr_region or state)[:2].upper(),
                        zip_code=postal_code,
                        listing_type=self.listing_type,
                        description=name,
                    )
                )
            except Exception as exc:
                logger.debug("[craigslist] Skipping item: %s", exc)

        return results

    @staticmethod
    def _extract_price_from_name(name: str) -> Optional[float]:
        match = re.search(r"\$\s?([\d,]+)", name)
        if match:
            try:
                return float(match.group(1).replace(",", ""))
            except ValueError:
                pass
        return None
