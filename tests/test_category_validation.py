import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import arxivscraper


class TestCategoryValidation:
    """Test category validation in Scraper initialization."""

    def test_valid_base_category(self):
        """Test that valid base categories are accepted."""
        valid_categories = ["cs", "physics", "math", "stat", "econ", "eess"]
        for cat in valid_categories:
            # Should not raise an error
            scraper = arxivscraper.Scraper(
                category=cat, date_from="2025-01-01", date_until="2025-01-02"
            )
            assert scraper.cat == cat

    def test_valid_subcategory(self):
        """Test that valid subcategories are accepted."""
        valid_subcats = [
            "cs:SE",
            "cs.SE",
            "cond-mat:soft",
            "cond-mat.soft",
            "stat.ML",
            "econ.EM",
            "eess.SY",
        ]
        for subcat in valid_subcats:
            # Should not raise an error
            scraper = arxivscraper.Scraper(
                category=subcat, date_from="2025-01-01", date_until="2025-01-02"
            )
            assert scraper.cat == subcat

    def test_invalid_category_raises_error(self):
        """Test that invalid categories raise ValueError."""
        invalid_categories = ["cs:INVALID", "foo", "cs.INVALID", "invalid:cat"]
        for cat in invalid_categories:
            with pytest.raises(ValueError) as exc_info:
                arxivscraper.Scraper(
                    category=cat, date_from="2025-01-01", date_until="2025-01-02"
                )
            assert "Invalid category" in str(exc_info.value)

    def test_physics_subcategory_oai_format(self):
        """Physics sub-subcategories map to physics:<base>:<sub> in OAI-PMH."""
        for cat, expected in [
            ("cond-mat.soft", "physics:cond-mat:soft"),
            ("cond-mat:soft", "physics:cond-mat:soft"),
            ("astro-ph.CO", "physics:astro-ph:CO"),
            ("physics:cond-mat:soft", "physics:cond-mat:soft"),
        ]:
            scraper = arxivscraper.Scraper(
                category=cat, date_from="2025-01-01", date_until="2025-01-02"
            )
            assert f"set={expected}" in scraper.url
