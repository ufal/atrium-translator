"""Tests for utils.invalid_xpaths: a field list is checked before anything is translated (D13)."""

from __future__ import annotations

from lxml import etree

from utils import XPATH_PREFIXES, invalid_xpaths, process_metadata_xml


def test_the_example_field_list_is_valid():
    from pathlib import Path

    lines = Path("amcr-fields.example.txt").read_text(encoding="utf-8").splitlines()
    xpaths = [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]
    assert xpaths and invalid_xpaths(xpaths) == []


def test_a_syntax_error_and_an_unknown_prefix_are_named_with_their_reason():
    problems = invalid_xpaths(["//amcr:popis", "//amcr:popis[", "//tei:TEI", "//oai:metadata//amcr:nazev"])
    assert [xpath for xpath, _ in problems] == ["//amcr:popis[", "//tei:TEI"]
    assert all(reason for _, reason in problems)


def test_an_xpath_that_matches_nothing_is_not_an_error():
    assert invalid_xpaths(["//amcr:amcr/amcr:projekt/amcr:popis"]) == []


def test_the_prefixes_are_the_two_the_records_use():
    assert set(XPATH_PREFIXES) == {"amcr", "oai"}


def test_an_xpath_the_record_cannot_answer_fails_the_document(tmp_path):
    """Past the list check, an evaluation error fails the document instead of skipping the field."""
    import pytest

    record = tmp_path / "record.xml"
    record.write_text(
        '<amcr:amcr xmlns:amcr="https://api.aiscr.cz/schema/amcr/2.2/"><amcr:dokument>'
        "<amcr:popis>Text.</amcr:popis></amcr:dokument></amcr:amcr>",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="cannot be evaluated"):
        process_metadata_xml(record, tmp_path / "out.xml", ["//tei:TEI"], None, "cs", "en")
    assert etree.parse(str(record)) is not None
