"""
scrapers/craigslist.py  –  Scraper for Craigslist housing listings.

Craigslist provides RSS feeds for housing sub-categories which are much more
scraper-friendly than their HTML pages.  We use the RSS feed for initial
discovery and then fetch individual listing pages for details.
"""

from __future__ import annotations

import logging
import re
from typing import Iterator, Optional
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup

from .base import BaseScraper
from ..models.listing import Listing

logger = logging.getLogger(__name__)

# Craigslist city subdomains → (display_city, state)
CRAIGSLIST_SITES = {
    "newyork":    ("New York",       "NY"),
    "losangeles": ("Los Angeles",    "CA"),
    "chicago":    ("Chicago",        "IL"),
    "houston":    ("Houston",        "TX"),
    "phoenix":    ("Phoenix",        "AZ"),
    "seattle":    ("Seattle",        "WA"),
    "denver":     ("Denver",         "CO"),
    "atlanta":    ("Atlanta",        "GA"),
    "miami":      ("Miami",          "FL"),
    "boston":     ("Boston",         "MA"),
    "portland":   ("Portland",       "OR"),
    "austin":     ("Austin",         "TX"),
}

# Housing categories
CATEGORIES = {
    "for_sale": "reo",   # real estate by owner
    "for_rent": "apa",   # apartments / housing
}


class CraigslistScraper(BaseScraper):
    """Scrapes housing listings from Craigslist RSS feeds."""

    source = "craigslist"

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
        rss_url = (
            f"https://{subdomain}.craigslist.org/search/{self.category}"
            f"?format=rss&availabilityMode=0"
        )
        for page_offset in range(0, self.max_pages * 25, 25):
            url = f"{rss_url}&s={page_offset}"
            try:
                resp = self._get(url, headers={"Accept": "application/rss+xml, text/xml"})
            except Exception as exc:
                logger.warning("[craigslist] Failed at offset %d for %s: %s",
                               page_offset, subdomain, exc)
                break

            items = self._parse_rss(resp.text, city, state)
            if not items:
                break
            yield from items

    def _parse_rss(self, xml_text: str, city: str, state: str) -> list:
        results = []
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            logger.warning("[craigslist] RSS parse error: %s", exc)
            return results

        ns = {"dc": "http://purl.org/dc/elements/1.1/"}
        channel = root.find("channel")
        if channel is None:
            return results

        for item in channel.findall("item"):
            try:
                title_el = item.find("title")
                link_el = item.find("link")
                desc_el = item.find("description")

                title = title_el.text.strip() if title_el is not None else ""
                link = link_el.text.strip() if link_el is not None else ""
                description = desc_el.text or "" if desc_el is not None else ""

                price = self._extract_price_from_title(title)
                address = self._extract_address(title, description)

                results.append(Listing(
                    url=link,
                    source=self.source,
                    price=price,
                    address=address,
                    city=city,
                    state=state,
                    zip_code=None,
                    listing_type=self.listing_type,
                    description=self._clean(BeautifulSoup(description, "lxml").get_text()),
                ))
            except Exception as exc:
                logger.debug("[craigslist] Skipping item: %s", exc)

        return results

    # ── price / address extraction ────────────────────────────────────────────

    @staticmethod
    def _extract_price_from_title(title: str) -> Optional[float]:
        match = re.search(r"\$\s?([\d,]+)", title)
        if match:
            try:
                return float(match.group(1).replace(",", ""))
            except ValueError:
                pass
        return None

    @staticmethod
    def _extract_address(title: str, description: str) -> str:
        """
        Craigslist doesn't provide structured addresses; we do a best-effort
        extraction from the title and description.
        """
        # Titles often contain the address directly: "2BR 1BA - 123 Main St $1500"
        addr_match = re.search(
            r"\b(\d{1,5})\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})\s+(St|Ave|Blvd|Dr|Rd|Ln|Way|Ct|Pl|Pkwy)\b",
            title,
        )
        if addr_match:
            return addr_match.group(0)
        # Fall back to generic neighbourhood from title
        return title[:80] if title else "Address not listed"
