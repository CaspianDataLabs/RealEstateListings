"""
scrapers/zillow.py  –  Scraper for Zillow.com listings.

Strategy
--------
Zillow's public search page renders data as JSON inside a <script id="__NEXT_DATA__">
tag (Next.js pattern).  We parse that JSON to extract listing cards without
relying on fragile CSS selectors.

Rate limiting / robots.txt
--------------------------
We respect a polite delay between pages and randomise user-agents.  For
production use consider a residential proxy pool and/or the Zillow Bridge API.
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

BASE_URL = "https://www.zillow.com"


class ZillowScraper(BaseScraper):
    """Scrapes for-sale and for-rent listings from Zillow."""

    source = "zillow"
    use_playwright = True

    # US metros to search (city, state pairs)
    DEFAULT_MARKETS = [
        ("New York", "NY"),
        ("Los Angeles", "CA"),
        ("Chicago", "IL"),
        ("Houston", "TX"),
        ("Phoenix", "AZ"),
        ("Philadelphia", "PA"),
        ("San Antonio", "TX"),
        ("San Diego", "CA"),
        ("Dallas", "TX"),
        ("San Jose", "CA"),
    ]

    def __init__(
        self, markets: Optional[list] = None, listing_type: str = "for_sale", **kwargs
    ):
        super().__init__(**kwargs)
        self.markets = markets or self.DEFAULT_MARKETS
        self.listing_type = listing_type

    def scrape(self) -> Iterator[Listing]:
        for city, state in self.markets:
            logger.info("[zillow] Scraping %s, %s", city, state)
            yield from self._scrape_market(city, state)

    def _scrape_market(self, city: str, state: str) -> Iterator[Listing]:
        slug = f"{city.lower().replace(' ', '-')}-{state.lower()}"
        if self.listing_type == "for_rent":
            search_url = f"{BASE_URL}/{slug}/rentals/"
        else:
            search_url = f"{BASE_URL}/{slug}/homes/"

        for page in range(1, self.max_pages + 1):
            url = f"{search_url}{page}_p/" if page > 1 else search_url
            try:
                if self._use_playwright:
                    html = self._get_playwright(url)
                else:
                    resp = self._get(url)
                    html = resp.text
            except Exception as exc:
                logger.warning("[zillow] Failed page %d for %s: %s", page, city, exc)
                break

            listings = list(self._parse_page(html, city, state))
            if not listings:
                logger.debug("[zillow] No more results for %s at page %d", city, page)
                break

            yield from listings

    def _parse_page(self, html: str, city: str, state: str) -> Iterator[Listing]:
        """Extract listings from Next.js JSON blob embedded in the page."""
        soup = BeautifulSoup(html, "lxml")

        # Try Next.js __NEXT_DATA__ first
        script = soup.find("script", {"id": "__NEXT_DATA__"})
        if script and script.string:
            yield from self._parse_next_data(script.string, city, state)
            return

        # Fall back to searching for the search results JSON
        for script in soup.find_all("script", type="text/javascript"):
            text = script.string or ""
            if '"zpid"' in text:
                match = re.search(
                    r'"listResults"\s*:\s*(\[.*?\])\s*[,}]', text, re.DOTALL
                )
                if match:
                    try:
                        results = json.loads(match.group(1))
                        yield from self._parse_result_list(results, city, state)
                        return
                    except json.JSONDecodeError:
                        pass

        logger.debug("[zillow] Could not extract JSON data from page (city=%s)", city)

    def _parse_next_data(
        self, json_str: str, city: str, state: str
    ) -> Iterator[Listing]:
        try:
            data = json.loads(json_str)
        except json.JSONDecodeError:
            return

        # Path varies by page layout; try common paths
        search_paths = [
            [
                "props",
                "pageProps",
                "searchPageState",
                "cat1",
                "searchResults",
                "listResults",
            ],
            [
                "props",
                "pageProps",
                "initialReduxState",
                "queryClient",
                "search",
                "listResults",
            ],
        ]
        results = None
        for path in search_paths:
            node = data
            try:
                for key in path:
                    node = node[key]
                results = node
                break
            except (KeyError, TypeError):
                continue

        if results:
            yield from self._parse_result_list(results, city, state)

    def _parse_result_list(
        self, results: list, city: str, state: str
    ) -> Iterator[Listing]:
        for item in results:
            if not isinstance(item, dict):
                continue
            try:
                yield self._item_to_listing(item, city, state)
            except Exception as exc:
                logger.debug("[zillow] Skipping item due to error: %s", exc)

    def _item_to_listing(self, item: dict, city: str, state: str) -> Listing:
        detail_url = item.get("detailUrl", "")
        if detail_url and not detail_url.startswith("http"):
            detail_url = BASE_URL + detail_url

        raw_price = item.get("price", "") or item.get("unformattedPrice", "")
        price = self._parse_price(str(raw_price))

        address = self._clean(item.get("address", "")) or "Unknown"
        raw_city = self._clean(item.get("addressCity", city))
        raw_state = self._clean(item.get("addressState", state))
        zip_code = self._clean(item.get("addressZipcode"))

        beds = item.get("beds") or item.get("bedrooms")
        baths = item.get("baths") or item.get("bathrooms")
        sqft_raw = item.get("area") or item.get("livingArea")

        raw_type = item.get("hdpData", {}).get("homeInfo", {}).get("homeType", "")
        prop_type = raw_type.lower().replace("_", " ") if raw_type else None

        return Listing(
            url=detail_url or f"{BASE_URL}/homedetails/{item.get('zpid', 'unknown')}",
            source=self.source,
            price=price,
            address=address,
            city=raw_city or city,
            state=(raw_state or state)[:2].upper(),
            zip_code=zip_code,
            bedrooms=float(beds) if beds is not None else None,
            bathrooms=float(baths) if baths is not None else None,
            sqft=float(sqft_raw) if sqft_raw is not None else None,
            property_type=prop_type,
            listing_type=self.listing_type,
            image_url=item.get("imgSrc"),
        )
