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
    "--sources",
    "-s",
    multiple=True,
    default=["zillow", "realtor", "craigslist", "redfin"],
    show_default=True,
    help="Sources to scrape (can be repeated).",
)
@click.option("--db", default="listings.duckdb", show_default=True, help="DuckDB path.")
@click.option(
    "--delay", default=1.5, show_default=True, help="Seconds between requests."
)
@click.option("--max-pages", default=5, show_default=True, help="Pages per market.")
def run(sources: tuple, db: str, delay: float, max_pages: int) -> None:
    """Scrape listings and save to DuckDB."""
    console.print(f"[bold]Starting scrape[/bold] – sources: {list(sources)}, db: {db}")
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
@click.option(
    "--output",
    "-o",
    type=click.Choice(["table", "csv", "excel"]),
    default="table",
    help="Output format.",
)
@click.option("--output-file", help="Output file path (required for csv/excel).")
def query(db: str, sql: str, output: str, output_file: str | None) -> None:
    """Run an arbitrary SQL query against the database."""
    if output in ("csv", "excel") and not output_file:
        console.print(
            "[bold red]Error:[/bold red] --output-file is required for csv/excel output."
        )
        return

    with Scraper(db_path=db) as s:
        df = s.query(sql)

    if output == "table":
        console.print(df.to_string())
    elif output == "csv":
        df.to_csv(output_file, index=False)
        console.print(f"[bold green]Wrote[/bold green] {len(df)} rows to {output_file}")
    elif output == "excel":
        df.to_excel(output_file, index=False, engine="openpyxl")
        console.print(f"[bold green]Wrote[/bold green] {len(df)} rows to {output_file}")


@main.command()
@click.option("--db", default="listings.duckdb", show_default=True)
@click.option(
    "--port", default=8050, show_default=True, help="Port for the dashboard server."
)
@click.option("--debug", "debug_mode", is_flag=True, help="Enable Dash debug mode.")
def dashboard(db: str, port: int, debug_mode: bool) -> None:
    """Launch the Plotly Dash dashboard."""
    from .visualization import run_dashboard

    console.print(f"[bold]Starting dashboard[/bold] – db: {db}, port: {port}")
    run_dashboard(db_path=db, port=port, debug=debug_mode)
