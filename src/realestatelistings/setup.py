from setuptools import setup, find_packages

setup(
    name="realestate_scraper",
    version="1.0.0",
    description="Scrapes real estate listings across the US and stores data in DuckDB",
    author="Your Name",
    packages=find_packages(),
    python_requires=">=3.9",
    install_requires=[
        "duckdb>=0.10.0",
        "requests>=2.31.0",
        "beautifulsoup4>=4.12.0",
        "lxml>=4.9.0",
        "httpx>=0.27.0",
        "tenacity>=8.2.0",
        "rich>=13.0.0",
        "click>=8.1.0",
        "python-dotenv>=1.0.0",
        "fake-useragent>=1.4.0",
    ],
    entry_points={
        "console_scripts": [
            "realestate-scraper=realestate_scraper.cli:main",
        ],
    },
)
