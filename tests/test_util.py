import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from arxivscraper import util


def test_create_arxiv_category_markdown_table_returns_empty_on_none():
    with patch("arxivscraper.util.get_arxiv_sets", return_value=None):
        assert util.create_arxiv_category_markdown_table() == ""


def test_create_arxiv_category_markdown_table_formats_rows():
    sample = [{"setSpec": "cs", "setName": "Computer Science"}]
    with patch("arxivscraper.util.get_arxiv_sets", return_value=sample):
        table = util.create_arxiv_category_markdown_table()
    assert "| Code | Category |" in table
    assert "| `cs` | Computer Science |" in table
