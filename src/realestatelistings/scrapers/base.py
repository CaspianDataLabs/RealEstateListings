from __future__ import annotations

import logging
import re
import time
from abc import ABC
from typing import Any, Iterator, Optional

import requests
from playwright import sync_api
from playwright_stealth import stealth as stealth_module


logger = logging.getLogger(__name__)


class BaseScraper(ABC):
    """Base class for all scrapers with common functionality."""

    source: str

    def __init__(self, delay: float = 1.5, max_pages: int = 5, **kwargs: Any) -> None:
        self.delay = delay
        self.max_pages = max_pages
        self._playwright = None
        self._browser = None
        self._context = None
        self._stealth_ctx = None
        self._use_playwright = getattr(self, "use_playwright", False)

    def __enter__(self) -> "BaseScraper":
        if self._use_playwright:
            self._stealth_ctx = stealth_module.Stealth().use_sync(
                sync_api.sync_playwright()
            )
            self._playwright = self._stealth_ctx.__enter__()
            self._browser = self._playwright.chromium.launch(headless=True)
            self._context = self._browser.new_context(
                viewport={"width": 1920, "height": 1080},
            )
        return self

    def __exit__(self, *_args: Any) -> None:
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._stealth_ctx:
            try:
                self._stealth_ctx.__exit__(None, None, None)
            except Exception:
                pass

    def scrape(self) -> Iterator[Any]:
        """Yield Listing objects. Must be implemented by subclasses."""
        raise NotImplementedError

    def _get(
        self, url: str, headers: Optional[dict] = None, **kwargs: Any
    ) -> requests.Response:
        """
        Perform an HTTP GET request with basic rate limiting.
        """
        time.sleep(self.delay)
        default_headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
        }
        if headers:
            default_headers.update(headers)
        return requests.get(url, headers=default_headers, timeout=30, **kwargs)

    def _get_playwright(self, url: str, wait_for: Optional[str] = None) -> str:
        """
        Perform an HTTP GET request using Playwright with stealth.
        """
        time.sleep(self.delay)
        page = self._context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            if wait_for:
                page.wait_for_selector(wait_for, timeout=10000)
            return page.content()
        finally:
            page.close()

    @staticmethod
    def _clean(value: Optional[str]) -> Optional[str]:
        """Clean and normalize a string value."""
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned if cleaned else None

    @staticmethod
    def _parse_price(value: str) -> Optional[float]:
        """
        Parse price string to float.
        Handles formats like '$450,000', '450000', '$450K', etc.
        """
        if not value:
            return None

        cleaned = re.sub(r"[\$,\s]", "", str(value))

        multiplier = 1.0
        if cleaned.upper().endswith("K"):
            multiplier = 1000.0
            cleaned = cleaned[:-1]
        elif cleaned.upper().endswith("M"):
            multiplier = 1000000.0
            cleaned = cleaned[:-1]

        try:
            return float(cleaned) * multiplier
        except (ValueError, TypeError):
            return None
