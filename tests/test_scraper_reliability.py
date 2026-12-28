import os
import sys
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import arxivscraper

PAGE_1 = b"""<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <ListRecords>
    <record>
      <header><identifier>oai:arXiv.org:2501.00001</identifier></header>
      <metadata>
        <arXiv xmlns="http://arxiv.org/OAI/arXiv/">
          <id>2501.00001</id>
          <title>Scaling Laws for LLMs</title>
        </arXiv>
      </metadata>
    </record>
    <resumptionToken>page2</resumptionToken>
  </ListRecords>
</OAI-PMH>
"""

PAGE_2 = b"""<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <ListRecords>
    <record>
      <header><identifier>oai:arXiv.org:2501.00002</identifier></header>
      <metadata>
        <arXiv xmlns="http://arxiv.org/OAI/arXiv/">
          <id>2501.00002</id>
          <title>Second Paper</title>
        </arXiv>
      </metadata>
    </record>
  </ListRecords>
</OAI-PMH>
"""

NO_RECORDS_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <error code="noRecordsMatch">No records match the criteria.</error>
</OAI-PMH>
"""

BAD_TOKEN_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <error code="badResumptionToken">Token expired.</error>
</OAI-PMH>
"""


def test_fetch_xml_sends_user_agent_header():
    scraper = arxivscraper.Scraper(category="cs.SE", user_agent="my-research-bot/1.0")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"<ok/>"

    with patch(
        "arxivscraper.arxivscraper.urlopen", return_value=FakeResponse()
    ) as mock_urlopen:
        scraper._fetch_xml(scraper.url)
        req = mock_urlopen.call_args[0][0]
        assert req.get_header("User-agent") == "my-research-bot/1.0"


def test_iter_scrape_streams_and_forwards_lowercase():
    scraper = arxivscraper.Scraper(
        category="cs.SE",
        date_from="2025-01-01",
        date_until="2025-01-02",
        lowercase=False,
    )
    with patch.object(scraper, "_fetch_xml", side_effect=[PAGE_1, PAGE_2]):
        records = list(scraper.iter_scrape())

    assert [r["id"] for r in records] == ["2501.00001", "2501.00002"]
    assert records[0]["title"] == "Scaling Laws for LLMs"


@pytest.mark.parametrize("method", ["iter_records", "iter_scrape"])
def test_iteration_is_lazy_within_a_page_and_across_pages(method):
    predicate = Mock(return_value=True)
    scraper = arxivscraper.Scraper(category="cs.SE", filter_func=predicate)
    second = PAGE_2.split(b"<ListRecords>")[1].split(b"</ListRecords>")[0]
    page = PAGE_1.replace(b"<resumptionToken>", second + b"<resumptionToken>")
    with patch.object(scraper, "_fetch_xml", side_effect=[page, PAGE_2]) as fetch:
        records = getattr(scraper, method)()
        fetch.assert_not_called()
        assert next(records)["id"] == "2501.00001"
        predicate.assert_called_once()
        records.close()
        fetch.assert_called_once()


def test_progress_counts_raw_records_and_keeps_the_last_reported_size():
    progress = []
    scraper = arxivscraper.Scraper(category="cs.SE", filters={"title": ["second"]})
    first = PAGE_1.replace(
        b"<resumptionToken>",
        b'<record><header status="deleted"/></record><resumptionToken completeListSize="4">',
    )
    with patch.object(scraper, "_fetch_xml", side_effect=[first, PAGE_2]):
        records = scraper.iter_records(progress_callback=lambda *p: progress.append(p))
        assert [r["id"] for r in records] == ["2501.00002"]
    assert progress == [(2, 4), (3, 4)]


def test_progress_accepts_unknown_and_revised_totals():
    progress = []
    scraper = arxivscraper.Scraper(category="cs.SE")
    pages = [
        PAGE_1.replace(b"<resumptionToken>", b'<resumptionToken completeListSize="bad">'),
        PAGE_1.replace(b"<resumptionToken>", b'<resumptionToken completeListSize="5">'),
        PAGE_2.replace(
            b"</ListRecords>", b'<resumptionToken completeListSize="3"/></ListRecords>'
        ),
    ]
    with patch.object(scraper, "_fetch_xml", side_effect=pages):
        records = scraper.iter_records(progress_callback=lambda *p: progress.append(p))
        assert len(list(records)) == 3
    assert progress == [(1, None), (2, 5), (3, 3)]


def test_deduplication_is_opt_in_and_local_to_one_iteration():
    duplicate = PAGE_2.replace(b"2501.00002", b"2501.00001")
    scraper = arxivscraper.Scraper(category="cs.SE")
    with patch.object(scraper, "_fetch_xml", side_effect=[PAGE_1, duplicate] * 4):
        assert len(list(scraper.iter_records(deduplicate=True))) == 1
        assert len(list(scraper.iter_records(deduplicate=True))) == 1
        assert len(list(scraper.iter_records())) == 2
        assert len(scraper.scrape()) == 2


def test_deduplicate_after_filtering_and_leave_missing_ids_alone():
    scraper = arxivscraper.Scraper(category="cs.SE", filters={"title": ["second"]})
    duplicate = PAGE_2.replace(b"2501.00002", b"2501.00001")
    with patch.object(scraper, "_fetch_xml", side_effect=[PAGE_1, duplicate]):
        assert [r["id"] for r in scraper.iter_records(deduplicate=True)] == ["2501.00001"]
    missing = PAGE_2.replace(b"<id>2501.00002</id>", b"")
    first = missing.replace(
        b"</ListRecords>", b"<resumptionToken>next</resumptionToken></ListRecords>"
    )
    with patch.object(scraper, "_fetch_xml", side_effect=[first, missing]):
        assert len(list(scraper.iter_records(deduplicate=True))) == 2


def test_callback_errors_are_not_swallowed_as_scraping_errors():
    def fail(done, size):
        raise RuntimeError("progress failed")

    scraper = arxivscraper.Scraper(category="cs.SE")
    with patch.object(scraper, "_fetch_xml", return_value=PAGE_1) as fetch:
        with pytest.raises(RuntimeError, match="progress failed"):
            list(scraper.iter_records(progress_callback=fail))
        fetch.assert_called_once()


def test_invalid_progress_callback():
    with pytest.raises(TypeError, match="progress_callback must be callable"):
        next(arxivscraper.Scraper(category="cs.SE").iter_records(progress_callback=True))


def test_oai_no_records_match_returns_empty_even_when_raising():
    scraper = arxivscraper.Scraper(
        category="cs.SE",
        date_from="2025-01-01",
        date_until="2025-01-02",
        raise_on_error=True,
    )
    with patch.object(scraper, "_fetch_xml", return_value=NO_RECORDS_XML):
        assert scraper.scrape() == []


def test_oai_error_raises_only_when_raise_on_error_enabled():
    scraper_default = arxivscraper.Scraper(
        category="cs.SE", date_from="2025-01-01", date_until="2025-01-02"
    )
    with patch.object(scraper_default, "_fetch_xml", return_value=BAD_TOKEN_XML):
        assert scraper_default.scrape() == []

    scraper_strict = arxivscraper.Scraper(
        category="cs.SE",
        date_from="2025-01-01",
        date_until="2025-01-02",
        raise_on_error=True,
    )
    with patch.object(scraper_strict, "_fetch_xml", return_value=BAD_TOKEN_XML):
        with pytest.raises(RuntimeError, match="badResumptionToken"):
            scraper_strict.scrape()
