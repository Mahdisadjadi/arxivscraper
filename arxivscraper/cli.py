"""Command-line argument parsing for arxivscraper."""

import argparse
import json

from .constants import DEFAULT_RETRY_DELAY, DEFAULT_TIMEOUT


def get_arguments():
    parser = argparse.ArgumentParser(description="Scrape ArXiv for eprints")
    parser.add_argument(
        "--category",
        type=str,
        help="The category of scraped records",
        required=True,
    )
    parser.add_argument(
        "--date_from",
        type=str,
        help="starting date in format 'YYYY-MM-DD'",
        required=False,
        default=None,
    )
    parser.add_argument(
        "--date_until",
        type=str,
        help="final date in format 'YYYY-MM-DD'",
        required=False,
        default=None,
    )
    parser.add_argument(
        "--t",
        type=int,
        help="Waiting time between subsequent calls to API, triggered by Error 503",
        required=False,
        default=DEFAULT_RETRY_DELAY,
    )
    parser.add_argument(
        "--timeout",
        type=int,
        help="Timeout in seconds after which the scraping stops",
        required=False,
        default=DEFAULT_TIMEOUT,
    )
    parser.add_argument(
        "--filters",
        type=json.loads,
        help="A JSON dictionary where keys are used to limit the saved results",
        required=False,
        default={},
    )
    return parser.parse_args()
