from typing import Dict, List

from .constants import ARXIV


class Record(object):
    """
    A class to hold a single record from ArXiv
    Each records contains the following properties:

    object should be of xml.etree.ElementTree.Element.
    """

    def __init__(self, xml_record, lowercase: bool = True):
        self.xml = xml_record
        self.lowercase = lowercase
        self.id = self._get_text(ARXIV, "id")
        self.url = "https://arxiv.org/abs/" + self.id
        self.title = self._get_text(ARXIV, "title")
        self.abstract = self._get_text(ARXIV, "abstract")
        self.cats = self._get_text(ARXIV, "categories")
        self.created = self._get_text(ARXIV, "created")
        self.updated = self._get_text(ARXIV, "updated")
        self.doi = self._get_text(ARXIV, "doi")
        self.authors = self._get_authors()
        self.affiliation = self._get_affiliation()

    def _get_text(self, namespace: str, tag: str) -> str:
        """Extracts text from an xml field"""
        try:
            text = self.xml.find(namespace + tag).text.strip().replace("\n", " ")
            return text.lower() if self.lowercase else text
        except AttributeError:
            return ""

    def _get_name(self, parent, attribute) -> str:
        """Extracts author name from an xml field"""
        elem = parent.find(ARXIV + attribute)
        if elem is not None and elem.text:
            text = elem.text.strip()
            return text.lower() if self.lowercase else text
        return ""

    def _get_authors(self) -> List[str]:
        """Extract name of authors"""
        authors_xml = self.xml.findall(ARXIV + "authors/" + ARXIV + "author")
        full_names = []
        for author in authors_xml:
            parts = [
                part
                for part in (
                    self._get_name(author, "forenames"),
                    self._get_name(author, "keyname"),
                )
                if part
            ]
            if parts:
                full_names.append(" ".join(parts))
        return full_names

    def _get_affiliation(self) -> List[str]:
        """Extract affiliation of authors"""
        authors = self.xml.findall(ARXIV + "authors/" + ARXIV + "author")
        affiliations = []
        for author in authors:
            aff = author.find(ARXIV + "affiliation")
            if aff is not None and aff.text:
                affiliations.append(aff.text.lower() if self.lowercase else aff.text)
        return affiliations

    def output(self) -> Dict:
        """Data for each paper record"""
        d = {
            "title": self.title,
            "id": self.id,
            "abstract": self.abstract,
            "categories": self.cats,
            "doi": self.doi,
            "created": self.created,
            "updated": self.updated,
            "authors": self.authors,
            "affiliation": self.affiliation,
            "url": self.url,
        }
        return d
