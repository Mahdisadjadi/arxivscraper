import os
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from arxivscraper.record import Record

SAMPLE_XML = """
<arXiv xmlns="http://arxiv.org/OAI/arXiv/">
  <id>2501.00001</id>
  <title>Scaling Laws for
LLMs and GNNs</title>
  <abstract>We study DNA folding with LLM agents.</abstract>
  <categories>cs.LG cond-mat.soft</categories>
  <created>2025-01-01</created>
  <updated>2025-01-02</updated>
  <doi>10.1000/XYZ.123</doi>
  <authors>
    <author>
      <forenames>Jane</forenames>
      <keyname>Doe</keyname>
      <affiliation>UIUC</affiliation>
    </author>
    <author>
      <keyname>CMS Collaboration</keyname>
    </author>
  </authors>
</arXiv>
"""


def test_record_defaults_to_lowercase():
    record = Record(ET.fromstring(SAMPLE_XML)).output()
    assert record["title"] == "scaling laws for llms and gnns"
    assert record["abstract"] == "we study dna folding with llm agents."
    assert record["categories"] == "cs.lg cond-mat.soft"
    assert record["doi"] == "10.1000/xyz.123"
    assert record["authors"] == ["jane doe", "cms collaboration"]
    assert record["affiliation"] == ["uiuc"]


def test_record_preserves_original_casing():
    record = Record(ET.fromstring(SAMPLE_XML), lowercase=False).output()
    assert record["title"] == "Scaling Laws for LLMs and GNNs"
    assert record["abstract"] == "We study DNA folding with LLM agents."
    assert record["categories"] == "cs.LG cond-mat.soft"
    assert record["doi"] == "10.1000/XYZ.123"
    assert record["authors"] == ["Jane Doe", "CMS Collaboration"]
    assert record["affiliation"] == ["UIUC"]
    assert record["url"] == "https://arxiv.org/abs/2501.00001"


def test_record_collapses_whitespace():
    xml = SAMPLE_XML.replace("Scaling Laws for\nLLMs", "Scaling  Laws\n  for\tLLMs")
    record = Record(ET.fromstring(xml), lowercase=False).output()
    assert record["title"] == "Scaling Laws for LLMs and GNNs"


def test_record_exposes_extra_arxiv_fields():
    extra = """
  <comments>12 pages,
  3 figures</comments>
  <journal-ref>Phys. Rev. D 1 (2025) 2</journal-ref>
  <report-no>CERN-1</report-no>
  <license>http://creativecommons.org/licenses/by/4.0/</license>
  <msc-class>68T07</msc-class>
  <acm-class>I.2.6</acm-class>
</arXiv>"""
    xml = SAMPLE_XML.replace("</arXiv>", extra)
    record = Record(ET.fromstring(xml), lowercase=False).output()
    assert record["comments"] == "12 pages, 3 figures"
    assert record["journal_ref"] == "Phys. Rev. D 1 (2025) 2"
    assert record["report_no"] == "CERN-1"
    assert record["license"] == "http://creativecommons.org/licenses/by/4.0/"
    assert record["msc_class"] == "68T07"
    assert record["acm_class"] == "I.2.6"
    assert Record(ET.fromstring(xml)).output()["acm_class"] == "i.2.6"


def test_missing_extra_fields_are_empty():
    record = Record(ET.fromstring(SAMPLE_XML)).output()
    for key in ("comments", "journal_ref", "report_no", "license", "msc_class", "acm_class"):
        assert record[key] == ""
