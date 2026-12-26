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


def test_get_affiliation_preserves_present_when_some_authors_lack_it():
    record = _make_record(
        """
        <author>
          <keyname>Doe</keyname>
          <forenames>Jane</forenames>
          <affiliation>MIT</affiliation>
        </author>
        <author>
          <keyname>Smith</keyname>
          <forenames>John</forenames>
        </author>
        <author>
          <keyname>Roe</keyname>
          <forenames>Alex</forenames>
          <affiliation>Stanford</affiliation>
        </author>
        """
    )
    assert record.affiliation == ["mit", "stanford"]


def test_get_affiliation_returns_empty_list_when_none_present():
    record = _make_record(
        """
        <author>
          <keyname>Doe</keyname>
          <forenames>Jane</forenames>
        </author>
        """
    )
    assert record.affiliation == []


def test_get_affiliation_skips_empty_tag():
    record = _make_record(
        """
        <author>
          <keyname>Doe</keyname>
          <forenames>Jane</forenames>
          <affiliation></affiliation>
        </author>
        <author>
          <keyname>Smith</keyname>
          <forenames>John</forenames>
          <affiliation>Berkeley</affiliation>
        </author>
        """
    )
    assert record.affiliation == ["berkeley"]
