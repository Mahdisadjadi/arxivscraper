"""Filtering helpers for scraped arXiv records."""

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


def record_matches_filters(
    record: Dict,
    filters: Dict[str, List[str]],
    filter_mode: str = "any",
) -> bool:
    """Evaluate keyword `filters` against `record` according to `filter_mode`."""
    if filter_mode == "any":
        for key, words in filters.items():
            values = get_filterable_values(record, key)
            if values is None:
                continue
            if any(
                word.lower() in val.lower() for word in words for val in values
            ):
                return True
        return False

    if filter_mode == "all":
        for key, words in filters.items():
            values = get_filterable_values(record, key)
            if values is None:
                return False
            for word in words:
                word_lower = word.lower()
                if not any(word_lower in val.lower() for val in values):
                    return False
        return True

    # filter_mode == "all_keys": OR within each key, AND across keys
    for key, words in filters.items():
        values = get_filterable_values(record, key)
        if values is None:
            return False
        if not words:
            continue
        if not any(
            word.lower() in val.lower() for word in words for val in values
        ):
            return False
    return True


def apply_filters(
    record: Dict,
    filters: Dict[str, List[str]],
    filter_mode: str = "any",
    filter_func: Optional[Callable[[Dict], bool]] = None,
) -> bool:
    """Apply keyword filters and optional `filter_func` (combined with AND)."""
    if filters and not record_matches_filters(record, filters, filter_mode):
        return False
    if filter_func is not None:
        return bool(filter_func(record))
    return True
