"""
models/listing.py  –  Core data model for a real estate listing.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Listing:
    """Represents a single real estate listing."""

    # ── required ────────────────────────────────────────────────────────────
    url: str
    source: str  # e.g. "zillow", "realtor", "craigslist", "redfin"
    price: Optional[float]  # USD; None if not listed
    address: str
    city: str
    state: str  # 2-letter abbreviation
    zip_code: Optional[str]

    # ── optional details ─────────────────────────────────────────────────────
    bedrooms: Optional[float] = None
    bathrooms: Optional[float] = None
    sqft: Optional[float] = None
    property_type: Optional[str] = None  # house, condo, apartment, land, …
    listing_type: Optional[str] = None   # for_sale, for_rent
    description: Optional[str] = None
    image_url: Optional[str] = None

    # ── metadata ─────────────────────────────────────────────────────────────
    scraped_at: datetime = field(default_factory=datetime.utcnow)
    listing_id: str = field(init=False)

    # ── computed on post-init ────────────────────────────────────────────────
    def __post_init__(self) -> None:
        self.url = self.url.strip()
        self.state = self.state.upper().strip()
        self.listing_id = self._compute_id()

    # ── helpers ───────────────────────────────────────────────────────────────
    def _compute_id(self) -> str:
        """
        Stable, deterministic ID used as the primary key in DuckDB.

        We hash (source + normalised URL) so that re-scraping the same
        listing never creates a duplicate row, even if the price changed.
        """
        raw = f"{self.source}::{self._normalise_url(self.url)}"
        return hashlib.sha256(raw.encode()).hexdigest()

    @staticmethod
    def _normalise_url(url: str) -> str:
        """Strip utm / tracking query params so equivalent URLs match."""
        # Remove common tracking parameters
        url = re.sub(r"[?&](utm_[^&]+|ref=[^&]+|source=[^&]+)", "", url)
        url = url.rstrip("?&").rstrip("/")
        return url

    @property
    def location(self) -> str:
        parts = [self.address, self.city, self.state]
        if self.zip_code:
            parts.append(self.zip_code)
        return ", ".join(p for p in parts if p)

    def to_dict(self) -> dict:
        return {
            "listing_id": self.listing_id,
            "source": self.source,
            "url": self.url,
            "price": self.price,
            "address": self.address,
            "city": self.city,
            "state": self.state,
            "zip_code": self.zip_code,
            "bedrooms": self.bedrooms,
            "bathrooms": self.bathrooms,
            "sqft": self.sqft,
            "property_type": self.property_type,
            "listing_type": self.listing_type,
            "description": self.description,
            "image_url": self.image_url,
            "scraped_at": self.scraped_at.isoformat(),
        }
