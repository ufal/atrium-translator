"""
tests/test_utils.py
===================
Unit tests for utils.py:
  - validate_xml_with_xsd
  - process_metadata_xml

Design notes
------------
* No ML models, no network, no GPU required.
* The translator and identifier are always replaced with MagicMock objects
  (provided by conftest.py fixtures) so the tests are purely structural.
* All file I/O uses pytest's ``tmp_path`` fixture so tests are hermetic.
* The ``TestProcessAmcrXml`` class name and the AMCR sample fixture are kept:
  the fixture genuinely loads an AMCR/OAI-PMH document, even though the function
  under test (``process_metadata_xml``) is schema-agnostic.
"""

from pathlib import Path

import pytest
from lxml import etree

from utils import load_xsd, process_metadata_xml, validate_xml_with_xsd

# ── constants shared across test classes ─────────────────────────────────────

AMCR_NS = "https://api.aiscr.cz/schema/amcr/2.2/"

# XPaths that match the sample_amcr.xml fixture
XPATH_POPIS = "//amcr:amcr/amcr:dokument/amcr:popis"
XPATH_POZNAM = "//amcr:amcr/amcr:dokument/amcr:poznamka"

# Minimal XSD that accepts <root> with optional <child> elements
_SAMPLE_XSD = """\
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
  <xs:element name="root">
    <xs:complexType>
      <xs:sequence>
        <xs:element name="child" type="xs:string"
                    minOccurs="0" maxOccurs="unbounded"/>
      </xs:sequence>
    </xs:complexType>
  </xs:element>
</xs:schema>"""


# ════════════════════════════════════════════════════════════════════════════
# load_xsd & validate_xml_with_xsd
# ════════════════════════════════════════════════════════════════════════════


class TestValidateXmlWithXsd:
    """Tests for load_xsd and validate_xml_with_xsd."""

    def _xsd_file(self, tmp_path: Path, content: str = _SAMPLE_XSD) -> Path:
        p = tmp_path / "schema.xsd"
        p.write_text(content, encoding="utf-8")
        return p

    def test_valid_xml_returns_true_and_empty_log(self, tmp_path):
        xsd = self._xsd_file(tmp_path)
        schema = load_xsd(str(xsd))
        tree = etree.ElementTree(etree.fromstring("<root><child>ok</child></root>"))
        valid, log = validate_xml_with_xsd(tree, schema)
        assert valid is True
        assert log == ""

    def test_xml_with_wrong_root_returns_false(self, tmp_path):
        xsd = self._xsd_file(tmp_path)
        schema = load_xsd(str(xsd))
        tree = etree.ElementTree(etree.fromstring("<wrong_root/>"))
        valid, log = validate_xml_with_xsd(tree, schema)
        assert valid is False
        assert log

    def test_missing_schema_file_raises_exception(self, tmp_path):
        with pytest.raises(Exception):
            load_xsd(str(tmp_path / "no_such.xsd"))

    def test_root_element_with_no_children_satisfies_min_occurs_zero(self, tmp_path):
        xsd = self._xsd_file(tmp_path)
        schema = load_xsd(str(xsd))
        tree = etree.ElementTree(etree.fromstring("<root/>"))
        valid, _ = validate_xml_with_xsd(tree, schema)
        assert valid is True


# ════════════════════════════════════════════════════════════════════════════
# process_metadata_xml
# ════════════════════════════════════════════════════════════════════════════


class TestProcessAmcrXml:
    """
    Tests for process_metadata_xml(input_path, output_path, xpaths, translator,
                                   src_lang, tgt_lang, xsd_schema, csv_writer, identifier).
    """

    # ── translation ──────────────────────────────────────────────────────────

    def test_popis_element_text_is_replaced(self, amcr_xml_file, tmp_path, mock_translator):
        out = tmp_path / "out.xml"
        process_metadata_xml(amcr_xml_file, out, [XPATH_POPIS], mock_translator, "cs", "en")

        root = etree.parse(str(out)).getroot()
        popis_elems = root.findall(f".//{{{AMCR_NS}}}popis")
        assert popis_elems, "<amcr:popis> element missing from output"
        assert popis_elems[0].text.startswith("[TR:")

    def test_translator_called_once_per_matched_element(self, amcr_xml_file, tmp_path, mock_translator):
        out = tmp_path / "out.xml"
        process_metadata_xml(
            amcr_xml_file,
            out,
            [XPATH_POPIS, XPATH_POZNAM],
            mock_translator,
            "cs",
            "en",
        )
        assert mock_translator.translate.call_count == 2

    def test_original_text_is_passed_to_translator(self, amcr_xml_file, tmp_path, mock_translator):
        out = tmp_path / "out.xml"
        process_metadata_xml(amcr_xml_file, out, [XPATH_POPIS], mock_translator, "cs", "en")

        call_args = mock_translator.translate.call_args
        source_text_arg = call_args[0][0]
        assert "Stará Boleslav" in source_text_arg

    # ── CSV logging ───────────────────────────────────────────────────────────

    def test_csv_row_written_for_each_translated_element(self, amcr_xml_file, tmp_path, mock_translator, csv_sink):
        writer, rows = csv_sink
        out = tmp_path / "out.xml"
        process_metadata_xml(amcr_xml_file, out, [XPATH_POPIS], mock_translator, "cs", "en", csv_writer=writer)
        assert len(rows) == 1

    def test_csv_row_columns_are_correct(self, amcr_xml_file, tmp_path, mock_translator, csv_sink):
        writer, rows = csv_sink
        out = tmp_path / "out.xml"
        process_metadata_xml(amcr_xml_file, out, [XPATH_POPIS], mock_translator, "cs", "en", csv_writer=writer)
        row = rows[0]
        assert row[1] == ""
        assert row[2] == XPATH_POPIS
        assert "Stará Boleslav" in row[3]
        assert row[4].startswith("[TR:")

    # ── language detection ────────────────────────────────────────────────────

    def test_auto_src_lang_invokes_identifier(self, amcr_xml_file, tmp_path, mock_translator, mock_identifier):
        out = tmp_path / "out.xml"
        process_metadata_xml(
            amcr_xml_file, out, [XPATH_POPIS], mock_translator, "auto", "en", identifier=mock_identifier
        )
        # Once for the record as a whole, once for the field.
        assert mock_identifier.candidates.call_count == 2
        assert mock_translator.translate.call_args[0][1] == "cs"

    def test_auto_without_identifier_defaults_to_cs(self, amcr_xml_file, tmp_path, mock_translator):
        out = tmp_path / "out.xml"
        process_metadata_xml(amcr_xml_file, out, [XPATH_POPIS], mock_translator, "auto", "en", identifier=None)
        call_args = mock_translator.translate.call_args[0]
        assert call_args[1] == "cs"

    # ── edge cases ────────────────────────────────────────────────────────────

    def test_element_with_empty_text_is_not_translated(self, tmp_path, mock_translator):
        xml_content = (
            f'<?xml version="1.0" encoding="utf-8"?>\n'
            f'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
            f"<GetRecord><record><metadata>"
            f'<amcr:amcr xmlns:amcr="{AMCR_NS}">'
            f"<amcr:dokument><amcr:popis></amcr:popis></amcr:dokument>"
            f"</amcr:amcr></metadata></record></GetRecord></OAI-PMH>"
        )
        src = tmp_path / "empty.xml"
        src.write_text(xml_content, encoding="utf-8")
        process_metadata_xml(src, tmp_path / "out.xml", [XPATH_POPIS], mock_translator, "cs", "en")
        mock_translator.translate.assert_not_called()

    def test_xpath_with_no_match_does_not_raise(self, amcr_xml_file, tmp_path, mock_translator):
        out = tmp_path / "out.xml"
        process_metadata_xml(
            amcr_xml_file,
            out,
            ["//amcr:amcr/amcr:nonexistent_field"],
            mock_translator,
            "cs",
            "en",
        )
        assert out.exists()
        mock_translator.translate.assert_not_called()

    def test_output_file_is_parseable_xml(self, amcr_xml_file, tmp_path, mock_translator):
        out = tmp_path / "out.xml"
        process_metadata_xml(amcr_xml_file, out, [XPATH_POPIS], mock_translator, "cs", "en")
        assert out.exists()
        tree = etree.parse(str(out))
        assert tree.getroot() is not None

    def test_multiple_xpaths_two_csv_rows(self, amcr_xml_file, tmp_path, mock_translator, csv_sink):
        writer, rows = csv_sink
        out = tmp_path / "out.xml"
        process_metadata_xml(
            amcr_xml_file, out, [XPATH_POPIS, XPATH_POZNAM], mock_translator, "cs", "en", csv_writer=writer
        )
        assert len(rows) == 2
