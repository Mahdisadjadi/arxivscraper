import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from arxivscraper.record import Record


def _make_record(authors_xml: str) -> Record:
    xml_str = f"""
    <arXiv xmlns="http://arxiv.org/OAI/arXiv/">
      <id>2501.00001</id>
      <authors>{authors_xml}</authors>
    </arXiv>
    """
    return Record(ET.fromstring(xml_str))


def test_get_authors_omits_missing_forenames_and_keyname_placeholders():
    record = _make_record(
        """
        <author>
          <keyname>Doe</keyname>
          <forenames>Jane</forenames>
        </author>
        <author>
          <keyname>CMS Collaboration</keyname>
        </author>
        <author>
          <forenames>Alice</forenames>
        </author>
        <author>
        </author>
        """
    )
    assert record.authors == ["jane doe", "cms collaboration", "alice"]


def test_get_authors_handles_empty_tags():
    record = _make_record(
        """
        <author>
          <keyname>LIGO</keyname>
          <forenames>   </forenames>
        </author>
        """
    )
    assert record.authors == ["ligo"]
