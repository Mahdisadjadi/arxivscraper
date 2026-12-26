"""Command-line interface for arxivscraper."""

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Dict, Iterable, Optional, Sequence

from .constants import DEFAULT_RETRY_DELAY, DEFAULT_TIMEOUT, DEFAULT_USER_AGENT
from .filters import VALID_FILTER_MODES

CSV_FIELDNAMES = (
    "id",
    "title",
    "abstract",
    "categories",
    "doi",
    "created",
    "updated",
    "authors",
    "affiliation",
    "url",
)


def get_arguments(argv: Optional[Sequence[str]] = None):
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
    parser.add_argument(
        "--filter-mode",
        dest="filter_mode",
        choices=VALID_FILTER_MODES,
        default="any",
        help="How keyword --filters are combined (default: any)",
    )
    parser.add_argument(
        "--match-word-boundaries",
        dest="match_word_boundaries",
        action="store_true",
        help="Match --filters as whole words, so 'ai' does not match 'training'",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Optional output file path (.jsonl or .csv). Defaults to JSONL on stdout.",
    )
    parser.add_argument(
        "--format",
        dest="output_format",
        choices=("jsonl", "csv"),
        default=None,
        help="Output format override (inferred from --output extension otherwise).",
    )
    parser.add_argument(
        "--preserve-case",
        dest="preserve_case",
        action="store_true",
        default=False,
        help="Preserve original casing instead of lowercasing text fields.",
    )
    parser.add_argument(
        "--raise-on-error",
        dest="raise_on_error",
        action="store_true",
        default=False,
        help="Raise errors instead of stopping and returning partial results.",
    )
    parser.add_argument(
        "--user-agent",
        dest="user_agent",
        type=str,
        default=DEFAULT_USER_AGENT,
        help="Custom User-Agent header for OAI-PMH requests.",
    )
    return parser.parse_args(argv)


def _infer_format(output_path: Optional[str], output_format: Optional[str]) -> str:
    if output_format:
        return output_format
    if output_path and Path(output_path).suffix.lower() == ".csv":
        return "csv"
    return "jsonl"


def write_records(
    records: Iterable[Dict],
    output_path: Optional[str] = None,
    output_format: Optional[str] = None,
) -> int:
    """Write scraped records as JSONL or CSV to a file or stdout."""
    fmt = _infer_format(output_path, output_format)
    count = 0

    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.open("w", encoding="utf-8", newline="")
        should_close = True
    else:
        handle = sys.stdout
        should_close = False

    try:
        if fmt == "csv":
            writer = csv.DictWriter(handle, fieldnames=CSV_FIELDNAMES)
            writer.writeheader()
            for record in records:
                row = dict(record)
                for key in ("authors", "affiliation"):
                    if isinstance(row.get(key), list):
                        row[key] = "; ".join(row[key])
                writer.writerow({k: row.get(k, "") for k in CSV_FIELDNAMES})
                count += 1
        else:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
                count += 1
    finally:
        if should_close:
            handle.close()

    return count


def main(argv: Optional[Sequence[str]] = None) -> int:
    from .arxivscraper import Scraper

    args = get_arguments(argv)
    scraper = Scraper(
        category=args.category,
        date_from=args.date_from,
        date_until=args.date_until,
        t=args.t,
        timeout=args.timeout,
        filters=args.filters,
        filter_mode=args.filter_mode,
        match_word_boundaries=args.match_word_boundaries,
        user_agent=args.user_agent,
        lowercase=not args.preserve_case,
        raise_on_error=args.raise_on_error,
    )
    write_records(
        scraper.iter_scrape(),
        output_path=args.output,
        output_format=args.output_format,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
