import os
import sys
from unittest.mock import patch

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
