"""
scrapers/realtor.py  –  Scraper for Realtor.com listings.

Realtor.com embeds listing data as JSON-LD (schema.org) and also in a
``__NEXT_DATA__`` script tag.  We prefer the Next.js data which is richer.
"""

from __future__ import annotations

import json
import logging
from typing import Iterator, Optional

from bs4 import BeautifulSoup

from .base import BaseScraper
from ..models.listing import Listing

logger = logging.getLogger(__name__)

BASE_URL = "https://www.realtor.com"

# Realtor.com state code → slug mapping (a subset)
STATE_SLUGS = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New_Hampshire",
    "NJ": "New_Jersey",
    "NM": "New_Mexico",
    "NY": "New_York",
    "NC": "North_Carolina",
    "ND": "North_Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "RI": "Rhode_Island",
    "SC": "South_Carolina",
    "SD": "South_Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West_Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
}


class RealtorScraper(BaseScraper):
    """Scrapes for-sale listings from Realtor.com."""

    source = "realtor"
    use_playwright = True

    DEFAULT_STATES = ["NY", "CA", "TX", "FL", "WA", "IL", "CO", "GA"]

    def __init__(self, states: Optional[list] = None, **kwargs):
        super().__init__(**kwargs)
        self.states = states or self.DEFAULT_STATES

    def scrape(self) -> Iterator[Listing]:
        for state in self.states:
            logger.info("[realtor] Scraping state: %s", state)
            yield from self._scrape_state(state)

    def _scrape_state(self, state: str) -> Iterator[Listing]:
        state_name = STATE_SLUGS.get(state.upper(), state)
        for page in range(1, self.max_pages + 1):
            url = f"{BASE_URL}/realestateandhomes-search/{state_name}/pg-{page}"
            try:
                if self._use_playwright:
                    html = self._get_playwright(url)
                else:
                    resp = self._get(url)
                    html = resp.text
            except Exception as exc:
                logger.warning("[realtor] Failed page %d for %s: %s", page, state, exc)
                break

            listings = list(self._parse_page(html, state))
            if not listings:
                break
            yield from listings

    def _parse_page(self, html: str, state: str) -> Iterator[Listing]:
        soup = BeautifulSoup(html, "lxml")

        # Prefer Next.js data
        script = soup.find("script", {"id": "__NEXT_DATA__"})
        if script and script.string:
            try:
                data = json.loads(script.string)
                props = data.get("props", {}).get("pageProps", {})
                homes = props.get("initialReduxState", {}).get("relatedHomes", {}).get(
                    "list", []
                ) or props.get("searchResults", {}).get("home_search", {}).get(
                    "results", []
                )
                for home in homes:
                    try:
                        yield self._home_to_listing(home, state)
                    except Exception as exc:
                        logger.debug("[realtor] Skipping home: %s", exc)
                if homes:
                    return
            except (json.JSONDecodeError, AttributeError):
                pass

        # Fall back: JSON-LD schema.org blocks
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                obj = json.loads(tag.string or "")
                if isinstance(obj, list):
                    for item in obj:
                        if item.get("@type") == "SingleFamilyResidence":
                            yield self._ld_to_listing(item, state)
                elif obj.get("@type") == "SingleFamilyResidence":
                    yield self._ld_to_listing(obj, state)
            except Exception:
                pass

    def _home_to_listing(self, home: dict, state: str) -> Listing:
        loc = home.get("location", {})
        addr = loc.get("address", {})
        desc = home.get("description", {})

        price_raw = home.get("list_price") or home.get("price") or 0
        street = self._clean(addr.get("line", "")) or "Unknown"
        city = self._clean(addr.get("city", "")) or "Unknown"
        st = (self._clean(addr.get("state_code", state)) or state)[:2].upper()
        zip_code = self._clean(addr.get("postal_code"))

        listing_id = home.get("property_id") or home.get("listing_id", "")
        url = (
            f"{BASE_URL}/realestateandhomes-detail/{listing_id}"
            if listing_id
            else BASE_URL
        )

        return Listing(
            url=url,
            source=self.source,
            price=float(price_raw) if price_raw else None,
            address=street,
            city=city,
            state=st,
            zip_code=zip_code,
            bedrooms=desc.get("beds"),
            bathrooms=desc.get("baths_consolidated") or desc.get("baths"),
            sqft=desc.get("sqft"),
            property_type=desc.get("type", "").lower().replace("_", " ") or None,
            listing_type="for_sale",
            image_url=(home.get("primary_photo") or {}).get("href"),
        )

    def _ld_to_listing(self, obj: dict, state: str) -> Listing:
        addr = obj.get("address", {})
        offers = obj.get("offers", {})
        return Listing(
            url=obj.get("url", BASE_URL),
            source=self.source,
            price=self._parse_price(str(offers.get("price", ""))),
            address=addr.get("streetAddress", "Unknown"),
            city=addr.get("addressLocality", "Unknown"),
            state=(addr.get("addressRegion", state) or state)[:2].upper(),
            zip_code=addr.get("postalCode"),
            bedrooms=obj.get("numberOfRooms"),
            sqft=obj.get("floorSize", {}).get("value"),
            listing_type="for_sale",
        )
