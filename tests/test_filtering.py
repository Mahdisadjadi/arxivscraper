import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import arxivscraper

SAMPLE_RECORD = {
    "title": "deep learning for software engineering",
    "abstract": "we study large language models and pre-training for code.",
    "authors": ["jane doe", "john smith"],
    "affiliation": ["mit", "stanford"],
    "categories": "cs.se cs.lg",
}


class TestFilterValidation:
    def test_invalid_filter_mode_raises(self):
        with pytest.raises(ValueError, match="Invalid filter_mode"):
            arxivscraper.Scraper(category="cs.SE", filter_mode="invalid")

    def test_non_callable_filter_func_raises(self):
        with pytest.raises(TypeError, match="callable"):
            arxivscraper.Scraper(category="cs.SE", filter_func="not_callable")


class TestFilterModes:
    def test_any_mode_matches_single_keyword(self):
        scraper = arxivscraper.Scraper(
            category="cs.SE",
            filters={"title": ["quantum"], "authors": ["jane"]},
            filter_mode="any",
        )
        assert scraper._apply_filters(SAMPLE_RECORD) is True

    def test_all_mode_requires_every_word_in_every_key(self):
        scraper_hit = arxivscraper.Scraper(
            category="cs.SE",
            filters={"abstract": ["language models", "pre-training"], "authors": ["jane", "smith"]},
            filter_mode="all",
        )
        assert scraper_hit._apply_filters(SAMPLE_RECORD) is True

        scraper_miss = arxivscraper.Scraper(
            category="cs.SE",
            filters={"abstract": ["language models", "quantum"]},
            filter_mode="all",
        )
        assert scraper_miss._apply_filters(SAMPLE_RECORD) is False

    def test_all_mode_missing_key_returns_false(self):
        scraper = arxivscraper.Scraper(
            category="cs.SE",
            filters={"nonexistent": ["foo"]},
            filter_mode="all",
        )
        assert scraper._apply_filters(SAMPLE_RECORD) is False

    def test_all_keys_mode_or_within_key_and_across_keys(self):
        scraper_hit = arxivscraper.Scraper(
            category="cs.SE",
            filters={
                "categories": ["cs.AI", "cs.LG"],
                "abstract": ["quantum", "language models"],
            },
            filter_mode="all_keys",
        )
        assert scraper_hit._apply_filters(SAMPLE_RECORD) is True

        scraper_miss = arxivscraper.Scraper(
            category="cs.SE",
            filters={
                "categories": ["cs.AI", "cs.LG"],
                "abstract": ["quantum", "robotics"],
            },
            filter_mode="all_keys",
        )
        assert scraper_miss._apply_filters(SAMPLE_RECORD) is False

    def test_all_keys_mode_missing_key_returns_false(self):
        scraper = arxivscraper.Scraper(
            category="cs.SE",
            filters={"categories": ["cs.LG"], "nonexistent": ["foo"]},
            filter_mode="all_keys",
        )
        assert scraper._apply_filters(SAMPLE_RECORD) is False

    def test_all_keys_mode_skips_empty_word_list(self):
        scraper = arxivscraper.Scraper(
            category="cs.SE",
            filters={"categories": ["cs.LG"], "title": []},
            filter_mode="all_keys",
        )
        assert scraper._apply_filters(SAMPLE_RECORD) is True


class TestFilterFunc:
    def test_filter_func_only(self):
        scraper = arxivscraper.Scraper(
            category="cs.SE",
            filter_func=lambda r: "pre-training" in r["abstract"],
        )
        assert scraper.append_all is False
        assert scraper._apply_filters(SAMPLE_RECORD) is True

        scraper_false = arxivscraper.Scraper(
            category="cs.SE",
            filter_func=lambda r: "quantum" in r["abstract"],
        )
        assert scraper_false._apply_filters(SAMPLE_RECORD) is False

    def test_filter_func_combined_with_filters_and_short_circuits(self):
        calls = []

        def predicate(r):
            calls.append(r)
            return "pre-training" in r["abstract"]

        scraper_fail_filters = arxivscraper.Scraper(
            category="cs.SE",
            filters={"categories": ["cs.AI"]},
            filter_func=predicate,
        )
        assert scraper_fail_filters._apply_filters(SAMPLE_RECORD) is False
        assert len(calls) == 0

        scraper_pass_both = arxivscraper.Scraper(
            category="cs.SE",
            filters={"categories": ["cs.LG"]},
            filter_func=predicate,
        )
        assert scraper_pass_both._apply_filters(SAMPLE_RECORD) is True
        assert len(calls) == 1

    def test_no_filters_sets_append_all(self):
        scraper = arxivscraper.Scraper(category="cs.SE")
        assert scraper.append_all is True
