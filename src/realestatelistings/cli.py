"""
cli.py  –  Command-line interface for realestate_scraper.

Usage
-----
    realestate-scraper run --sources zillow craigslist --db listings.duckdb
    realestate-scraper stats --db listings.duckdb
    realestate-scraper query --db listings.duckdb --sql "SELECT * FROM listings LIMIT 5"
"""

from __future__ import annotations

import logging

import click
from rich.console import Console

from .scraper import Scraper

console = Console()


@click.group()
@click.option("--debug", is_flag=True, help="Enable debug logging.")
def main(debug: bool) -> None:
    """Real estate listing scraper → DuckDB."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


@main.command()
@click.option(
    "--sources", "-s",
    multiple=True,
    default=["zillow", "realtor", "craigslist", "redfin"],
    show_default=True,
    help="Sources to scrape (can be repeated).",
)
@click.option("--db", default="listings.duckdb", show_default=True, help="DuckDB path.")
@click.option("--delay", default=1.5, show_default=True, help="Seconds between requests.")
@click.option("--max-pages", default=5, show_default=True, help="Pages per market.")
def run(sources: tuple, db: str, delay: float, max_pages: int) -> None:
    """Scrape listings and save to DuckDB."""
    console.print(
        f"[bold]Starting scrape[/bold] – sources: {list(sources)}, db: {db}"
    )
    with Scraper(db_path=db, delay=delay, max_pages=max_pages) as s:
        totals = s.run(sources=list(sources))
    console.print(f"\n[bold green]Done![/bold green] {totals}")


@main.command()
@click.option("--db", default="listings.duckdb", show_default=True)
def stats(db: str) -> None:
    """Print summary statistics from DuckDB."""
    with Scraper(db_path=db) as s:
        s.stats()


@main.command()
@click.option("--db", default="listings.duckdb", show_default=True)
@click.option("--sql", required=True, help="SQL query to run.")
def query(db: str, sql: str) -> None:
    """Run an arbitrary SQL query against the database."""
    with Scraper(db_path=db) as s:
        df = s.query(sql)
    console.print(df.to_string())


if __name__ == "__main__":
    main()
