import datetime
import email.utils
import io
import os
import sys
import xml.etree.ElementTree as ET
from unittest.mock import patch
from urllib.error import HTTPError

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import arxivscraper
from arxivscraper.constants import BASE

SAMPLE_OAI_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <ListRecords>
    <record>
      <header><identifier>oai:arXiv.org:2501.00001</identifier></header>
      <metadata>
        <arXiv xmlns="http://arxiv.org/OAI/arXiv/">
          <id>2501.00001</id>
          <created>2025-01-01</created>
          <updated>2025-01-02</updated>
          <authors>
            <author>
              <keyname>Doe</keyname>
              <forenames>Jane</forenames>
              <affiliation>MIT</affiliation>
            </author>
          </authors>
          <title>Deep Learning for Software Engineering</title>
          <categories>cs.SE cs.LG</categories>
          <abstract>We study large language models for code.</abstract>
        </arXiv>
      </metadata>
    </record>
    <record>
      <header status="deleted"><identifier>oai:arXiv.org:2501.00002</identifier></header>
    </record>
    <resumptionToken>abc123</resumptionToken>
  </ListRecords>
</OAI-PMH>
"""


def test_parse_records_skips_deleted_records():
    scraper = arxivscraper.Scraper(
        category="cs.SE", date_from="2025-01-01", date_until="2025-01-02"
    )
    records = scraper._parse_records(SAMPLE_OAI_XML)
    assert len(records) == 1
    assert records[0]["id"] == "2501.00001"
    assert records[0]["authors"] == ["jane doe"]
    assert records[0]["affiliation"] == ["mit"]


def test_apply_filters_string_and_list_fields():
    record = {
        "title": "deep learning for software engineering",
        "abstract": "we study large language models for code.",
        "authors": ["jane doe", "john smith"],
        "affiliation": ["mit", "stanford"],
        "categories": "cs.se cs.lg",
    }

    scraper_title = arxivscraper.Scraper(
        category="cs.SE", filters={"title": ["Software"]}
    )
    assert scraper_title._apply_filters(record) is True

    scraper_author = arxivscraper.Scraper(
        category="cs.SE", filters={"authors": ["Jane"]}
    )
    assert scraper_author._apply_filters(record) is True

    scraper_miss = arxivscraper.Scraper(
        category="cs.SE", filters={"title": ["quantum"], "authors": ["alice"]}
    )
    assert scraper_miss._apply_filters(record) is False


def test_apply_filters_ignores_missing_and_non_string_keys():
    scraper = arxivscraper.Scraper(
        category="cs.SE", filters={"nonexistent": ["foo"], "count": ["1"]}
    )
    assert scraper._apply_filters({"count": 1}) is False


def test_get_next_url_no_double_question_mark():
    scraper = arxivscraper.Scraper(
        category="cs.SE", date_from="2025-01-01", date_until="2025-01-02"
    )
    next_url = scraper._get_next_url(SAMPLE_OAI_XML)
    assert next_url == f"{BASE}resumptionToken=abc123"
    assert next_url.count("?") == 1


def test_get_next_url_returns_none_without_token():
    xml_no_token = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <ListRecords></ListRecords>
    </OAI-PMH>"""
    scraper = arxivscraper.Scraper(
        category="cs.SE", date_from="2025-01-01", date_until="2025-01-02"
    )
    assert scraper._get_next_url(xml_no_token) is None


def test_get_next_url_urlencodes_resumption_token():
    xml_special_token = b"""<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <ListRecords>
        <resumptionToken>abc+123/456=789&amp;foo=bar</resumptionToken>
      </ListRecords>
    </OAI-PMH>"""
    scraper = arxivscraper.Scraper(
        category="cs.SE", date_from="2025-01-01", date_until="2025-01-02"
    )
    next_url = scraper._get_next_url(xml_special_token)
    assert next_url == f"{BASE}resumptionToken=abc%2B123%2F456%3D789%26foo%3Dbar"


def test_url_uses_oai_category_format():
    scraper = arxivscraper.Scraper(
        category="cs.SE", date_from="2025-01-01", date_until="2025-01-02"
    )
    assert "set=cs:cs:SE" in scraper.url
    assert "from=2025-01-01" in scraper.url
    assert "until=2025-01-02" in scraper.url


def test_parse_retry_after_handles_seconds_dates_and_invalid_values():
    scraper = arxivscraper.Scraper(category="cs.SE", t=30)
    assert scraper._parse_retry_after("12") == 12
    assert scraper._parse_retry_after(" -5 ") == 0
    assert scraper._parse_retry_after("") == 30
    assert scraper._parse_retry_after(None) == 30
    assert scraper._parse_retry_after("not-a-valid-header") == 30

    future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=20)
    http_date = email.utils.format_datetime(future, usegmt=True)
    parsed = scraper._parse_retry_after(http_date)
    assert 15 <= parsed <= 20


def test_fetch_xml_503_with_invalid_retry_after_falls_back_to_default():
    scraper = arxivscraper.Scraper(category="cs.SE", t=7, retry_attempts=2)
    err = HTTPError(
        scraper.url,
        503,
        "Service Unavailable",
        {"Retry-After": "invalid-value"},
        io.BytesIO(b""),
    )

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"<ok/>"

    with (
        patch("arxivscraper.arxivscraper.urlopen", side_effect=[err, FakeResponse()]),
        patch("arxivscraper.arxivscraper.time.sleep") as mock_sleep,
    ):
        assert scraper._fetch_xml(scraper.url) == b"<ok/>"
        mock_sleep.assert_called_once_with(7)


def test_fetch_xml_caps_socket_timeout_to_remaining_deadline():
    scraper = arxivscraper.Scraper(category="cs.SE", timeout=300)

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"<ok/>"

    with (
        patch("arxivscraper.arxivscraper.time.monotonic", return_value=100.0),
        patch(
            "arxivscraper.arxivscraper.urlopen", return_value=FakeResponse()
        ) as mock_urlopen,
    ):
        assert scraper._fetch_xml(scraper.url, deadline=115.0) == b"<ok/>"
        mock_urlopen.assert_called_once_with(scraper.url, timeout=15.0)


def test_fetch_xml_raises_when_deadline_expired():
    scraper = arxivscraper.Scraper(category="cs.SE", timeout=300)
    with patch("arxivscraper.arxivscraper.time.monotonic", return_value=120.0):
        with pytest.raises(TimeoutError, match="Scraping timeout exceeded"):
            scraper._fetch_xml(scraper.url, deadline=115.0)


def test_scrape_parses_each_page_xml_once():
    page_2 = b"""<?xml version="1.0" encoding="UTF-8"?>
    <OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
      <ListRecords>
        <record>
          <header><identifier>oai:arXiv.org:2501.00003</identifier></header>
          <metadata>
            <arXiv xmlns="http://arxiv.org/OAI/arXiv/">
              <id>2501.00003</id>
              <title>Second Page Paper</title>
            </arXiv>
          </metadata>
        </record>
      </ListRecords>
    </OAI-PMH>
    """
    scraper = arxivscraper.Scraper(
        category="cs.SE", date_from="2025-01-01", date_until="2025-01-02"
    )
    with (
        patch.object(scraper, "_fetch_xml", side_effect=[SAMPLE_OAI_XML, page_2]),
        patch(
            "arxivscraper.arxivscraper.ET.fromstring", wraps=ET.fromstring
        ) as mock_fromstring,
    ):
        records = scraper.scrape()

    assert len(records) == 2
    assert mock_fromstring.call_count == 2
