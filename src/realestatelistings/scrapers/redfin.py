"""
scrapers/redfin.py  –  Scraper for Redfin.com listings.

Redfin exposes a CSV download endpoint (gis-proto) and also a JSON stingray
API.  We use the stingray API as it's the most reliable public endpoint.
"""

from __future__ import annotations

import json
import logging
from typing import Iterator, Optional

from .base import BaseScraper
from ..models.listing import Listing

logger = logging.getLogger(__name__)

BASE_URL = "https://www.redfin.com"

# Redfin region IDs for major metros (type 6 = city)
REDFIN_REGIONS = [
    {"name": "New York", "state": "NY", "region_id": "17426", "region_type": 6},
    {"name": "Los Angeles", "state": "CA", "region_id": "11203", "region_type": 6},
    {"name": "Chicago", "state": "IL", "region_id": "29470", "region_type": 6},
    {"name": "Houston", "state": "TX", "region_id": "15034", "region_type": 6},
    {"name": "Phoenix", "state": "AZ", "region_id": "14785", "region_type": 6},
    {"name": "Philadelphia", "state": "PA", "region_id": "16517", "region_type": 6},
    {"name": "San Diego", "state": "CA", "region_id": "11973", "region_type": 6},
    {"name": "Dallas", "state": "TX", "region_id": "29813", "region_type": 6},
    {"name": "Seattle", "state": "WA", "region_id": "16163", "region_type": 6},
    {"name": "Denver", "state": "CO", "region_id": "29266", "region_type": 6},
]

# Redfin stingray API endpoint
STINGRAY_URL = (
    "{base}/stingray/api/gis?al=1&market={market}&num_homes={num}"
    "&ord=redfin-recommended-asc&page_number={page}"
    "&region_id={region_id}&region_type={region_type}"
    "&sf=1,2,3,5,6,7&start={start}&status=9&uipt=1,2,3,4,5,6&v=8"
)


class RedfinScraper(BaseScraper):
    """Scrapes for-sale listings from Redfin via their stingray API."""

    source = "redfin"

    def __init__(self, regions: Optional[list] = None, **kwargs):
        super().__init__(**kwargs)
        self.regions = regions or REDFIN_REGIONS

    def scrape(self) -> Iterator[Listing]:
        for region in self.regions:
            logger.info("[redfin] Scraping %s, %s", region["name"], region["state"])
            yield from self._scrape_region(region)

    def _scrape_region(self, region: dict) -> Iterator[Listing]:
        num_homes = 20
        market = region["name"].lower().replace(" ", "_")

        for page in range(1, self.max_pages + 1):
            start = (page - 1) * num_homes
            url = STINGRAY_URL.format(
                base=BASE_URL,
                market=market,
                num=num_homes,
                page=page,
                region_id=region["region_id"],
                region_type=region["region_type"],
                start=start,
            )
            try:
                resp = self._get(url, headers={"Accept": "application/json"})
            except Exception as exc:
                logger.warning(
                    "[redfin] Failed page %d for %s: %s", page, region["name"], exc
                )
                break

            # Redfin prefixes their JSON with "{}&&" to prevent XSSI
            text = resp.text
            if text.startswith("{}&&"):
                text = text[4:]

            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                logger.warning("[redfin] JSON decode error for %s", region["name"])
                break

            homes = data.get("payload", {}).get("homes", []) or data.get(
                "payload", {}
            ).get("recommendedHomeListing", {}).get("homes", [])

            if not homes:
                logger.debug(
                    "[redfin] No homes in response for %s pg %d", region["name"], page
                )
                break

            for home in homes:
                try:
                    yield self._home_to_listing(home, region)
                except Exception as exc:
                    logger.debug("[redfin] Skipping home: %s", exc)

    def _home_to_listing(self, home: dict, region: dict) -> Listing:
        url = BASE_URL + home.get("url", "")
        price_raw = home.get("price", {}).get("value") or home.get("listPrice")
        address_parts = home.get("streetLine", {})
        street = (
            address_parts.get("value", "")
            if isinstance(address_parts, dict)
            else str(address_parts)
        )
        city_raw = home.get("cityStateZip", {})
        city_str = (
            city_raw.get("value", "") if isinstance(city_raw, dict) else str(city_raw)
        )

        # city_str is usually "City, ST XXXXX"
        city = region["name"]
        zip_code = None
        parts = city_str.split(",")
        if len(parts) >= 2:
            city = parts[0].strip()
            rest = parts[1].strip().split()
            if len(rest) >= 2:
                zip_code = rest[-1]

        beds_raw = home.get("beds")
        baths_raw = home.get("baths")
        sqft_raw = home.get("sqFt", {})
        sqft = sqft_raw.get("value") if isinstance(sqft_raw, dict) else sqft_raw

        prop_type_raw = home.get("propertyType")
        if prop_type_raw is not None:
            prop_type = str(prop_type_raw).lower().replace("_", " ")
        else:
            prop_type = None

        return Listing(
            url=url,
            source=self.source,
            price=float(price_raw) if price_raw else None,
            address=street or "Unknown",
            city=city,
            state=region["state"],
            zip_code=zip_code,
            bedrooms=float(beds_raw) if beds_raw is not None else None,
            bathrooms=float(baths_raw) if baths_raw is not None else None,
            sqft=float(sqft) if sqft is not None else None,
            property_type=prop_type,
            listing_type="for_sale",
            image_url=home.get("url"),
        )
