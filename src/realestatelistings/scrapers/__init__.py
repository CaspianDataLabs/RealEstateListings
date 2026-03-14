from __future__ import annotations

from .base import BaseScraper
from .craigslist import CraigslistScraper
from .realtor import RealtorScraper
from .redfin import RedfinScraper
from .zillow import ZillowScraper

REGISTRY: dict[str, type[BaseScraper]] = {
    "zillow": ZillowScraper,
    "realtor": RealtorScraper,
    "redfin": RedfinScraper,
    "craigslist": CraigslistScraper,
}

__all__ = [
    "BaseScraper",
    "ZillowScraper",
    "RealtorScraper",
    "RedfinScraper",
    "CraigslistScraper",
    "REGISTRY",
]
