"""Filtering helpers for scraped arXiv records."""

import re
from typing import Callable, Dict, List, Optional

VALID_FILTER_MODES = ("any", "all", "all_keys")


def get_filterable_values(record: Dict, key: str) -> Optional[List[str]]:
    """Return a list of string values for a filterable record field, or None."""
    if key not in record:
        return None
    record_value = record[key]
    if isinstance(record_value, str):
        return [record_value]
    if isinstance(record_value, list):
        return record_value
    return None


def keyword_in_text(word: str, text: str, match_word_boundaries: bool = False) -> bool:
    """Case-insensitive search for `word` in `text`, optionally as a whole word."""
    if not match_word_boundaries:
        return word.lower() in text.lower()
    # Lookarounds instead of \b, which never matches after the "+" of "c++".
    pattern = rf"(?<!\w){re.escape(word.lower())}(?!\w)"
    return re.search(pattern, text.lower()) is not None


def record_matches_filters(
    record: Dict,
    filters: Dict[str, List[str]],
    filter_mode: str = "any",
    match_word_boundaries: bool = False,
) -> bool:
    """Evaluate keyword `filters` against `record` according to `filter_mode`."""

    def found(word: str, values: List[str]) -> bool:
        return any(keyword_in_text(word, val, match_word_boundaries) for val in values)

    if filter_mode == "any":
        for key, words in filters.items():
            values = get_filterable_values(record, key)
            if values is None:
                continue
            if any(found(word, values) for word in words):
                return True
        return False

    if filter_mode == "all":
        for key, words in filters.items():
            values = get_filterable_values(record, key)
            if values is None:
                return False
            if not all(found(word, values) for word in words):
                return False
        return True

    # filter_mode == "all_keys": OR within each key, AND across keys
    for key, words in filters.items():
        values = get_filterable_values(record, key)
        if values is None:
            return False
        if not words:
            continue
        if not any(found(word, values) for word in words):
            return False
    return True


def apply_filters(
    record: Dict,
    filters: Dict[str, List[str]],
    filter_mode: str = "any",
    filter_func: Optional[Callable[[Dict], bool]] = None,
    match_word_boundaries: bool = False,
) -> bool:
    """Apply keyword filters and optional `filter_func` (combined with AND)."""
    if filters and not record_matches_filters(
        record, filters, filter_mode, match_word_boundaries
    ):
        return False
    if filter_func is not None:
        return bool(filter_func(record))
    return True
