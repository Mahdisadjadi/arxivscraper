import csv
import json
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from arxivscraper import cli

SAMPLE_RECORDS = [
    {
        "id": "2501.00001",
        "title": "sample paper",
        "abstract": "an abstract",
        "categories": "cs.se",
        "doi": "",
        "created": "2025-01-01",
        "updated": "2025-01-02",
        "authors": ["jane doe", "john smith"],
        "affiliation": ["mit"],
        "url": "https://arxiv.org/abs/2501.00001",
    }
]


def test_main_writes_jsonl_file(tmp_path):
    out_file = tmp_path / "out.jsonl"
    with patch(
        "arxivscraper.arxivscraper.Scraper.iter_scrape",
        return_value=iter(SAMPLE_RECORDS),
    ):
        rc = cli.main(
            [
                "--category",
                "cs.SE",
                "--filter-mode",
                "all_keys",
                "--output",
                str(out_file),
            ]
        )

    assert rc == 0
    lines = out_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["id"] == "2501.00001"


def test_main_passes_match_word_boundaries():
    with patch("arxivscraper.arxivscraper.Scraper") as scraper:
        scraper.return_value.iter_scrape.return_value = []
        cli.main(["--category", "cs.SE"])
        assert scraper.call_args.kwargs["match_word_boundaries"] is False
        cli.main(["--category", "cs.SE", "--match-word-boundaries"])
        assert scraper.call_args.kwargs["match_word_boundaries"] is True


def test_main_writes_csv_file(tmp_path):
    out_file = tmp_path / "out.csv"
    with patch(
        "arxivscraper.arxivscraper.Scraper.iter_scrape",
        return_value=iter(SAMPLE_RECORDS),
    ):
        rc = cli.main(["--category", "cs.SE", "--output", str(out_file)])

    assert rc == 0
    with out_file.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["authors"] == "jane doe; john smith"


def test_main_defaults_to_stdout_jsonl(capsys):
    with patch(
        "arxivscraper.arxivscraper.Scraper.iter_scrape",
        return_value=iter(SAMPLE_RECORDS),
    ):
        rc = cli.main(["--category", "cs.SE"])

    assert rc == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out.strip())["id"] == "2501.00001"


def test_main_forwards_new_flags():
    with patch("arxivscraper.arxivscraper.Scraper") as mock_scraper:
        mock_scraper.return_value.iter_scrape.return_value = iter([])
        rc = cli.main(
            [
                "--category",
                "cond-mat.soft",
                "--preserve-case",
                "--raise-on-error",
                "--user-agent",
                "custom-agent/1.0",
            ]
        )

    assert rc == 0
    kwargs = mock_scraper.call_args.kwargs
    assert kwargs["lowercase"] is False
    assert kwargs["raise_on_error"] is True
    assert kwargs["user_agent"] == "custom-agent/1.0"
