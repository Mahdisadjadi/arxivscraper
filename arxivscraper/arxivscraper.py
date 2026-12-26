"""
This module provides a class `Scraper` to scrape ArXiv.org
for eprints in a specific category and date range. The
scraper can also filter the results based on the title,
abstract, authors, and affiliations. The results are
returned as a list of dictionaries.
"""

import argparse
import datetime
import json
import logging
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Callable, Dict, List, Literal, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from .constants import (
    ARXIV,
    BASE,
    DEFAULT_RETRY_ATTEMPTS,
    DEFAULT_RETRY_DELAY,
    DEFAULT_TIMEOUT,
    OAI,
    cats,
    subcats,
)
from .record import Record

logger = logging.getLogger(__name__)

VALID_FILTER_MODES = ("any", "all", "all_keys")

PHYSICS_RELATED_CATEGORIES = {
    "astro-ph": "physics:astro-ph",
    "cond-mat": "physics:cond-mat",
    "gr-qc": "physics:gr-qc",
    "hep-ex": "physics:hep-ex",
    "hep-lat": "physics:hep-lat",
    "hep-ph": "physics:hep-ph",
    "hep-th": "physics:hep-th",
    "math-ph": "physics:math-ph",
    "nlin": "physics:nlin",
    "nucl-ex": "physics:nucl-ex",
    "nucl-th": "physics:nucl-th",
    "quant-ph": "physics:quant-ph",
}


class Scraper(object):
    """
    A class to hold info about attributes of scraping,
    such as date range, categories, and number of returned
    records. If `date_from` is not provided, the first day of
    the current month will be used. If `date_until` is not provided,
    the current day will be used.

    Parameters
    ---------
    category: str
        The category of scraped records.
    date_from: str, optional
        Starting date in format 'YYYY-MM-DD'. Updated eprints are included even if
        they were created outside of the given date range. Default: first day of current month.
    date_until: str, optional
        Final date in format 'YYYY-MM-DD'. Updated eprints are included even if
        they were created outside of the given date range. Default: today.
    t: int, optional
        Waiting time between subsequent calls to API, triggered by Error 503.
    timeout: int, optional
        Timeout in seconds after which the scraping stops. Default: 300s.
    retry_attempts: int, optional
        Number of retry attempts in case of an error. Default: 5.
    filters: dict, optional
        A dictionary where keys are used to limit the saved results. Possible keys:
        categories, authors, title, abstract, affiliation. See the example below.
    filter_mode: {'any', 'all', 'all_keys'}, optional
        How keyword `filters` are combined. Default: 'any'.
        - 'any': match if any keyword in any key matches (logical OR).
        - 'all': match if every keyword in every key matches (logical AND).
        - 'all_keys': match if every key has at least one matching keyword
          (OR within each key, AND across keys).
    filter_func: callable, optional
        A predicate function taking a record dict and returning a bool. When both
        `filters` and `filter_func` are provided, they are combined with logical AND
        (`filter_func` only runs on records that pass `filters`).

    Example:
    Returning all eprints from `stat` category:

    ```
        import arxivscraper.arxivscraper as ax
        scraper = ax.Scraper(category='stat',date_from='2017-12-23',date_until='2017-12-25',t=10,
                 filters={'affiliation':['facebook'],'abstract':['learning']})
        output = scraper.scrape()
    ```
    """

    def __init__(
        self,
        category: str,
        date_from: Optional[str] = None,
        date_until: Optional[str] = None,
        t: int = DEFAULT_RETRY_DELAY,
        timeout: int = DEFAULT_TIMEOUT,
        retry_attempts: int = DEFAULT_RETRY_ATTEMPTS,
        filters: Optional[Dict[str, List[str]]] = None,
        filter_mode: Literal["any", "all", "all_keys"] = "any",
        filter_func: Optional[Callable[[Dict], bool]] = None,
    ):
        self.cat = str(category)
        self._validate_category(self.cat)
        if filter_mode not in VALID_FILTER_MODES:
            raise ValueError(
                f"Invalid filter_mode: '{filter_mode}'. "
                f"Expected one of {VALID_FILTER_MODES}."
            )
        if filter_func is not None and not callable(filter_func):
            raise TypeError("filter_func must be callable or None.")
        self.t = t
        self.retry_delay = t
        self.timeout = timeout
        self.retry_attempts = retry_attempts

        # Set the date range
        today = datetime.date.today()
        self.f = date_from if date_from else str(today.replace(day=1))
        self.u = date_until if date_until else str(today)

        # Format category for OAI-PMH API
        # Convert cs:SE or cs.SE to cs:cs:SE format required by arXiv OAI-PMH API
        oai_category = self._format_category_for_oai(self.cat)

        query_params = {
            "from": self.f,
            "until": self.u,
            "metadataPrefix": "arXiv",
            "set": oai_category,
        }
        self.url = f"{BASE}{urlencode(query_params, safe=':')}"

        self.filters: Dict[str, List[str]] = dict(filters) if filters else {}
        self.filter_mode = filter_mode
        self.filter_func = filter_func
        self.append_all = not self.filters and self.filter_func is None
        self.keys = list(self.filters.keys())

    def _validate_category(self, category: str) -> None:
        """Validate that the category is a valid arXiv category.

        Accepts formats:
        - Base categories: 'cs', 'cond-mat', 'physics', etc.
        - Subcategories: 'cs.SE', 'cs:SE', 'cond-mat.soft', etc.
        - Legacy format: 'physics:cond-mat', 'physics:astro-ph', etc.
        """
        if category in cats:
            return

        if category.startswith("physics:"):
            subcat = category[8:]
            if subcat in PHYSICS_RELATED_CATEGORIES:
                return

        for base in cats:
            if category.startswith(base + ".") or category.startswith(base + ":"):
                subcat_full = category[len(base) + 1 :]
                subcat_name = base + "." + subcat_full
                if subcat_name in subcats.get(base, []):
                    return

        available = ", ".join(sorted(cats))
        raise ValueError(
            f"Invalid category: '{category}'. "
            f"Valid base categories are: {available}. "
            f"Use format 'category', 'category:subcategory', 'category.subcategory', or legacy 'physics:subcategory'."
        )

    def _format_category_for_oai(self, category: str) -> str:
        """Format category for arXiv OAI-PMH API.

        Converts user-friendly format (cs.SE or cs:SE) to OAI-PMH format.
        - Base category in main fields (cs, math, etc.) -> base_category:base_category
        - Physics subcategories (astro-ph, cond-mat, etc.) -> physics:subcategory
        - Legacy physics format (physics:cond-mat) -> already formatted, return as-is
        - Other subcategories (cs.SE) -> base:base:subcat
        """
        if category in PHYSICS_RELATED_CATEGORIES:
            return PHYSICS_RELATED_CATEGORIES[category]

        if category.startswith("physics:"):
            return category

        if category in cats:
            return f"{category}:{category}"

        for base in cats:
            if category.startswith(base + ".") or category.startswith(base + ":"):
                subcat = category[len(base) + 1 :]
                return f"{base}:{base}:{subcat}"

        return category

    def _parse_retry_after(self, header_value: Optional[str]) -> int:
        """Parses an HTTP Retry-After header (delay-seconds or HTTP-date)."""
        if not header_value:
            return self.retry_delay
        value = header_value.strip()
        if not value:
            return self.retry_delay
        try:
            return max(0, int(value))
        except ValueError:
            pass
        try:
            retry_dt = parsedate_to_datetime(value)
            if retry_dt.tzinfo is None:
                retry_dt = retry_dt.replace(tzinfo=datetime.timezone.utc)
            now = datetime.datetime.now(datetime.timezone.utc)
            return max(0, int((retry_dt - now).total_seconds()))
        except (TypeError, ValueError, OverflowError):
            return self.retry_delay

    def _fetch_xml(self, url: str, deadline: Optional[float] = None) -> bytes:
        """Fetches the XML from the given URL with retry mechanism."""
        for attempt in range(self.retry_attempts):
            request_timeout = self.timeout
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("Scraping timeout exceeded.")
                request_timeout = min(self.timeout, remaining)
            try:
                with urlopen(url, timeout=request_timeout) as response:
                    return response.read()
            except HTTPError as e:
                if e.code == 503:
                    raw_retry_after = e.hdrs.get("retry-after") if e.hdrs else None
                    retry_after = self._parse_retry_after(raw_retry_after)
                    logger.warning("Got 503. Retrying after %s seconds.", retry_after)
                    if attempt == self.retry_attempts - 1:
                        raise
                    time.sleep(retry_after)
                else:
                    logger.warning(
                        "HTTP Error %s during attempt %s/%s: %s",
                        e.code,
                        attempt + 1,
                        self.retry_attempts,
                        e,
                    )
                    if attempt == self.retry_attempts - 1:
                        raise
                    sleep_time = self.retry_delay * (2**attempt)
                    logger.info("Retrying in %s seconds...", sleep_time)
                    time.sleep(sleep_time)
            except (URLError, OSError) as e:
                logger.warning(
                    "Error during attempt %s/%s: %s",
                    attempt + 1,
                    self.retry_attempts,
                    e,
                )
                if attempt == self.retry_attempts - 1:
                    raise
                sleep_time = self.retry_delay * (2**attempt)
                logger.info("Retrying in %s seconds...", sleep_time)
                time.sleep(sleep_time)
        return b""

    def _parse_records_from_root(self, root: ET.Element) -> List[Dict]:
        """Extracts records from a parsed OAI-PMH XML root element."""
        records = root.findall(OAI + "ListRecords/" + OAI + "record")
        extracted_records = []
        for record in records:
            metadata = record.find(OAI + "metadata")
            if metadata is None:
                continue
            meta = metadata.find(ARXIV + "arXiv")
            if meta is None:
                continue
            record_data = Record(meta).output()
            if self.append_all or self._apply_filters(record_data):
                extracted_records.append(record_data)
        return extracted_records

    def _parse_records(self, xml_data: bytes) -> List[Dict]:
        """Parses the XML and extracts records."""
        try:
            root = ET.fromstring(xml_data)
        except ET.ParseError as e:
            logger.error("XML parsing error: %s", e)
            return []

        return self._parse_records_from_root(root)

    @staticmethod
    def _get_filterable_values(record: Dict, key: str) -> Optional[List[str]]:
        """Returns a list of string values for a filterable record field, or None."""
        if key not in record:
            return None
        record_value = record[key]
        if isinstance(record_value, str):
            return [record_value]
        if isinstance(record_value, list):
            return record_value
        return None

    def _record_matches_filters(self, record: Dict) -> bool:
        """Evaluates keyword `filters` according to `filter_mode`."""
        if self.filter_mode == "any":
            for key in self.keys:
                values = self._get_filterable_values(record, key)
                if values is None:
                    continue
                if any(
                    word.lower() in val.lower()
                    for word in self.filters[key]
                    for val in values
                ):
                    return True
            return False

        if self.filter_mode == "all":
            for key in self.keys:
                values = self._get_filterable_values(record, key)
                if values is None:
                    return False
                for word in self.filters[key]:
                    word_lower = word.lower()
                    if not any(word_lower in val.lower() for val in values):
                        return False
            return True

        # filter_mode == "all_keys": OR within each key, AND across keys
        for key in self.keys:
            values = self._get_filterable_values(record, key)
            if values is None:
                return False
            words = self.filters[key]
            if not words:
                continue
            if not any(
                word.lower() in val.lower()
                for word in words
                for val in values
            ):
                return False
        return True

    def _apply_filters(self, record: Dict) -> bool:
        """Applies keyword filters and optional `filter_func` (combined with AND)."""
        if self.filters and not self._record_matches_filters(record):
            return False
        if self.filter_func is not None:
            return bool(self.filter_func(record))
        return True

    def _get_next_url_from_root(self, root: ET.Element) -> Optional[str]:
        """Extracts the resumption token URL from a parsed OAI-PMH XML root element."""
        list_records = root.find(OAI + "ListRecords")
        if list_records is None:
            return None
        token = list_records.find(OAI + "resumptionToken")
        if token is not None and token.text:
            return f"{BASE}{urlencode({'resumptionToken': token.text})}"
        return None

    def _get_next_url(self, xml_data: bytes) -> Optional[str]:
        """Extracts the resumption token to get the next page of results."""
        try:
            root = ET.fromstring(xml_data)
        except ET.ParseError:
            return None

        return self._get_next_url_from_root(root)

    def scrape(self) -> List[Dict]:
        """Scrapes records from ArXiv."""
        t0 = time.monotonic()
        deadline = t0 + self.timeout
        all_records: List[Dict] = []
        url: Optional[str] = self.url
        k = 1
        while url:
            logger.info("fetching up to %s records...", 1000 * k)
            try:
                xml_data = self._fetch_xml(url, deadline=deadline)
                if not xml_data:
                    logger.warning("No XML data received.")
                    break
                try:
                    root = ET.fromstring(xml_data)
                except ET.ParseError as e:
                    logger.error("XML parsing error: %s", e)
                    break
                all_records.extend(self._parse_records_from_root(root))
                url = self._get_next_url_from_root(root)
                k += 1
            except Exception as e:
                logger.error("Error during scraping: %s", e)
                break

            if time.monotonic() >= deadline:
                break

        t1 = time.monotonic()
        logger.info("Fetching is completed in %.1f seconds.", t1 - t0)
        logger.info("Total number of records: %s", len(all_records))
        return all_records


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
