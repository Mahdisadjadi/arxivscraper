import datetime
import email.utils
import io
import os
import sys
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
        assert mock_urlopen.call_count == 1
        req, kwargs = mock_urlopen.call_args[0][0], mock_urlopen.call_args[1]
        assert req.full_url == scraper.url
        assert kwargs["timeout"] == 15.0


def test_fetch_xml_raises_when_deadline_expired():
    scraper = arxivscraper.Scraper(category="cs.SE", timeout=300)
    with patch("arxivscraper.arxivscraper.time.monotonic", return_value=120.0):
        with pytest.raises(TimeoutError, match="Scraping timeout exceeded"):
            scraper._fetch_xml(scraper.url, deadline=115.0)


@pytest.mark.parametrize("value", ["2025/01/01", "01-01-2025", "2025-1-1", "20250101", "2025-02-30", "today"])
@pytest.mark.parametrize("name", ["date_from", "date_until"])
def test_invalid_date_raises(name, value):
    dates = {"date_from": "2025-01-01", "date_until": "2025-12-31", name: value}
    with pytest.raises(ValueError, match=f"Invalid {name}"):
        arxivscraper.Scraper(category="cs.SE", **dates)


def test_date_from_after_date_until_raises():
    with pytest.raises(ValueError, match="must not be after"):
        arxivscraper.Scraper(category="cs.SE", date_from="2025-01-02", date_until="2025-01-01")


def test_single_day_range_is_accepted():
    scraper = arxivscraper.Scraper(
        category="cs.SE", date_from="2025-01-01", date_until="2025-01-01"
    )
    assert "from=2025-01-01&until=2025-01-01" in scraper.url
