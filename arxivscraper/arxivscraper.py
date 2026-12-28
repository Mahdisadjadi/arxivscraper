"""
This module provides a class `Scraper` to scrape ArXiv.org
for eprints in a specific category and date range. The
scraper can also filter the results based on the title,
abstract, authors, and affiliations. The results are
returned as a list of dictionaries.
"""

import datetime
import logging
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from typing import Callable, Dict, Iterator, List, Literal, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .categories import (
    PHYSICS_RELATED_CATEGORIES,
    format_category_for_oai,
    validate_category,
)
from .cli import get_arguments
from .constants import (
    ARXIV,
    BASE,
    DEFAULT_RETRY_ATTEMPTS,
    DEFAULT_RETRY_DELAY,
    DEFAULT_TIMEOUT,
    DEFAULT_USER_AGENT,
    OAI,
)
from .filters import (
    VALID_FILTER_MODES,
    apply_filters,
    get_filterable_values,
    record_matches_filters,
)
from .record import Record

logger = logging.getLogger(__name__)
_RECORD_PATH = OAI + "ListRecords/" + OAI + "record"


def _complete_list_size(root: ET.Element) -> Optional[int]:
    """The server may omit its estimate or revise it between pages."""
    token = root.find(OAI + "ListRecords/" + OAI + "resumptionToken")
    if token is None:
        return None
    try:
        size = int(token.get("completeListSize", ""))
    except ValueError:
        return None
    return size if size > 0 else None

__all__ = [
    "PHYSICS_RELATED_CATEGORIES",
    "VALID_FILTER_MODES",
    "Scraper",
    "get_arguments",
]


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
        user_agent: str = DEFAULT_USER_AGENT,
        lowercase: bool = True,
        raise_on_error: bool = False,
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
        self.user_agent = user_agent
        self.lowercase = lowercase
        self.raise_on_error = raise_on_error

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
        validate_category(category)

    def _format_category_for_oai(self, category: str) -> str:
        return format_category_for_oai(category)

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
                req = Request(url, headers={"User-Agent": self.user_agent})
                with urlopen(req, timeout=request_timeout) as response:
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

    def _parse_record(self, record: ET.Element) -> Optional[Dict]:
        """Convert one record, skipping deleted entries and non-matches."""
        meta = record.find(OAI + "metadata/" + ARXIV + "arXiv")
        if meta is None:
            return None
        data = Record(meta, lowercase=self.lowercase).output()
        return data if self.append_all or self._apply_filters(data) else None

    def _parse_records_from_root(self, root: ET.Element) -> List[Dict]:
        return [
            data
            for record in root.iterfind(_RECORD_PATH)
            if (data := self._parse_record(record)) is not None
        ]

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
        return get_filterable_values(record, key)

    def _record_matches_filters(self, record: Dict) -> bool:
        return record_matches_filters(record, self.filters, self.filter_mode)

    def _apply_filters(self, record: Dict) -> bool:
        return apply_filters(record, self.filters, self.filter_mode, self.filter_func)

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

    def _check_oai_error(self, root: ET.Element) -> bool:
        """Inspect OAI-PMH <error> elements.

        Returns True when the response is a benign ``noRecordsMatch`` (stop cleanly).
        Raises RuntimeError for any other OAI-PMH error.
        """
        error_elem = root.find(OAI + "error")
        if error_elem is None:
            return False
        code = error_elem.attrib.get("code", "unknown")
        message = (error_elem.text or "").strip()
        if code == "noRecordsMatch":
            logger.info("No records matched query: %s", message or code)
            return True
        raise RuntimeError(f"OAI-PMH error ({code}): {message}")

    def iter_scrape(self) -> Iterator[Dict]:
        """Keep the existing streaming API for callers including the CLI."""
        return self.iter_records()

    def iter_records(
        self,
        *,
        progress_callback: Optional[Callable[[int, Optional[int]], None]] = None,
        deduplicate: bool = False,
    ) -> Iterator[Dict]:
        """Yield matching records one at a time.

        After each completed page, call progress_callback with the cumulative
        raw record count and latest completeListSize estimate (or None).
        With deduplicate=True, keep the first match per nonempty arXiv ID.
        """
        if progress_callback is not None and not callable(progress_callback):
            raise TypeError("progress_callback must be callable or None.")
        t0 = time.monotonic()
        deadline = t0 + self.timeout
        total = 0
        processed = 0
        estimated_size = None
        seen = set() if deduplicate else None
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
                    if self.raise_on_error:
                        raise
                    break
                if self._check_oai_error(root):
                    break
                for record in root.iterfind(_RECORD_PATH):
                    # OAI counts deleted, filtered and duplicate entries too.
                    processed += 1
                    record_data = self._parse_record(record)
                    if record_data is None:
                        continue
                    if seen is not None and record_data.get("id"):
                        if record_data["id"] in seen:
                            continue
                        seen.add(record_data["id"])
                    total += 1
                    yield record_data
                url = self._get_next_url_from_root(root)
                k += 1
            except Exception as e:
                logger.error("Error during scraping: %s", e)
                if self.raise_on_error:
                    raise
                break

            if progress_callback is not None:
                estimated_size = _complete_list_size(root) or estimated_size
                progress_callback(processed, estimated_size)

            if time.monotonic() >= deadline:
                break

        t1 = time.monotonic()
        logger.info("Fetching is completed in %.1f seconds.", t1 - t0)
        logger.info("Total number of records: %s", total)

    def scrape(self) -> List[Dict]:
        """Scrapes records from ArXiv."""
        return list(self.iter_scrape())
