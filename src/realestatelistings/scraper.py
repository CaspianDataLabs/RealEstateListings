"""
scraper.py  –  High-level orchestrator that runs scrapers and persists results.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from rich.console import Console
from rich.table import Table

from .database import Database
from .scrapers import REGISTRY

logger = logging.getLogger(__name__)
console = Console()

ALL_SOURCES = list(REGISTRY.keys())


class Scraper:
    """
    Orchestrates one or more source-specific scrapers and writes
    deduplicated listings to DuckDB.

    Parameters
    ----------
    db_path : str
        Path to the DuckDB database file (created if absent).
    delay : float
        Base delay in seconds between HTTP requests (per scraper).
    max_pages : int
        Maximum pages to crawl per market / region.

    Example
    -------
    ::

        from realestate_scraper import Scraper

        with Scraper("listings.duckdb") as s:
            s.run(sources=["zillow", "craigslist"])
            df = s.query("SELECT * FROM listings LIMIT 10")
            print(df)
    """

    def __init__(
        self,
        db_path: str = "listings.duckdb",
        delay: float = 1.5,
        max_pages: int = 5,
    ) -> None:
        self.db_path = db_path
        self.delay = delay
        self.max_pages = max_pages
        self.db = Database(db_path)

    # ── public API ────────────────────────────────────────────────────────────

    def run(
        self,
        sources: Optional[List[str]] = None,
        scraper_kwargs: Optional[dict] = None,
    ) -> dict:
        """
        Run all requested scrapers and persist listings to DuckDB.

        Parameters
        ----------
        sources : list[str] | None
            Which sources to run; defaults to all registered sources.
        scraper_kwargs : dict | None
            Extra keyword arguments forwarded to each scraper constructor,
            keyed by source name.  E.g. ``{"zillow": {"max_pages": 3}}``.

        Returns
        -------
        dict
            Aggregated counts: inserted, updated, skipped, errors.
        """
        sources = sources or ALL_SOURCES
        scraper_kwargs = scraper_kwargs or {}
        totals = {"inserted": 0, "updated": 0, "skipped": 0, "errors": 0}

        for source in sources:
            if source not in REGISTRY:
                console.print(f"[yellow]Unknown source '{source}' – skipping.[/yellow]")
                continue

            console.rule(f"[bold cyan]{source.upper()}[/bold cyan]")
            cls = REGISTRY[source]
            kwargs = {
                "delay": self.delay,
                "max_pages": self.max_pages,
                **scraper_kwargs.get(source, {}),
            }

            log_id = self.db.log_scrape_start(source)
            counts = {"inserted": 0, "updated": 0, "skipped": 0, "errors": 0}

            try:
                with cls(**kwargs) as scraper:
                    batch = []
                    for listing in scraper.scrape():
                        batch.append(listing)
                        if len(batch) >= 50:
                            result = self.db.upsert_many(batch)
                            _merge(counts, result)
                            _merge(totals, result)
                            console.print(
                                f"  [green]+{result['inserted']}[/green] inserted "
                                f"[yellow]~{result['updated']}[/yellow] updated "
                                f"[dim]{result['skipped']} skipped[/dim]"
                            )
                            batch = []

                    # Final partial batch
                    if batch:
                        result = self.db.upsert_many(batch)
                        _merge(counts, result)
                        _merge(totals, result)

                self.db.log_scrape_finish(log_id, counts, status="success")
                console.print(
                    f"[bold green]{source}[/bold green] done – "
                    f"{counts['inserted']} inserted, {counts['updated']} updated, "
                    f"{counts['skipped']} skipped"
                )

            except Exception as exc:
                counts["errors"] += 1
                totals["errors"] += 1
                logger.exception("[%s] Scraper crashed: %s", source, exc)
                self.db.log_scrape_finish(log_id, counts, status="failed")
                console.print(f"[bold red]{source} FAILED:[/bold red] {exc}")

        self._print_summary(totals)
        return totals

    def query(self, sql: str, params: Optional[list] = None):
        """Execute a SQL query and return a pandas DataFrame."""
        return self.db.query(sql, params)

    def stats(self) -> None:
        """Print a quick stats table to the console."""
        df = self.db.query(
            "SELECT source, state, COUNT(*) AS count, "
            "MIN(price) AS min_price, AVG(price) AS avg_price, MAX(price) AS max_price "
            "FROM listings GROUP BY source, state ORDER BY source, state"
        )
        table = Table(title="Listings Summary", show_lines=True)
        for col in df.columns:
            table.add_column(col, style="cyan")
        for _, row in df.iterrows():
            table.add_row(*[str(v) for v in row.values])
        console.print(table)

    def _print_summary(self, totals: dict) -> None:
        """Print final summary of the scrape run."""
        console.rule("[bold]Summary[/bold]")
        console.print(
            f"  [green]{totals['inserted']}[/green] inserted, "
            f"[yellow]{totals['updated']}[/yellow] updated, "
            f"[dim]{totals['skipped']}[/dim] skipped, "
            f"[red]{totals['errors']}[/red] errors"
        )

    # ── context manager ───────────────────────────────────────────────────────

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()


# ── helpers ───────────────────────────────────────────────────────────────────


def _merge(target: dict, source: dict) -> None:
    for k, v in source.items():
        target[k] = target.get(k, 0) + v
