"""tests/test_output_mode.py — the replace/append switch.

Issue #46 asked the tool's central open question: given an XML file, should the
translation REPLACE the source-language field or be APPENDED beside it? This file
covers the switch that makes the question answerable on real data instead of in the
abstract.

What is asserted here, and why each assertion exists:

* **Replace stays byte-for-byte what it was.** `--output-mode` defaults to replace, so
  every existing caller, the shipped samples and the Dockerfile's batch CMD are
  unaffected. A switch that quietly changed the default would be a far worse bug than
  the one it fixes.
* **Append keeps the source.** The entire point: with replace, the Czech is
  recoverable only from a sidecar CSV.
* **Append is idempotent.** Replace mode re-translates English into English on a second
  pass with nothing to notice it. Append can do better, because the `xml:lang` marker
  that makes the output readable also makes the re-run detectable.
"""

from __future__ import annotations

import logging

import pytest
from lxml import etree

from utils import (
    DEFAULT_OUTPUT_MODE,
    OUTPUT_MODE_APPEND,
    OUTPUT_MODE_REPLACE,
    XML_LANG,
    normalize_output_mode,
    process_metadata_xml,
)

AMCR_NS = "https://api.aiscr.cz/schema/amcr/2.2/"

# Shaped like AMČR metadata records (as data_samples/my_documents/ imitates them): a free-text field with
# no xml:lang (what the tool translates) beside a controlled-vocabulary field that
# carries one (what it deliberately leaves alone).
_METADATA_XML = f"""<?xml version="1.0" encoding="utf-8"?>
<amcr:amcr xmlns:amcr="{AMCR_NS}">
  <amcr:lokalita>
    <amcr:okres xml:lang="cs" id="ruian-3210">Praha-zapad</amcr:okres>
    <amcr:chranene_udaje>
      <amcr:nazev>Davle - kultovni areal</amcr:nazev>
      <amcr:popis>Benediktinsky klaster.</amcr:popis>
    </amcr:chranene_udaje>
  </amcr:lokalita>
</amcr:amcr>
""".encode()

_XPATHS = [
    "//amcr:amcr/amcr:lokalita/amcr:chranene_udaje/amcr:nazev",
    "//amcr:amcr/amcr:lokalita/amcr:chranene_udaje/amcr:popis",
]


class _StubTranslator:
    """Deterministic stand-in: prefixes EN: so a translation is identifiable."""

    name = "lindat"
    vocabulary: dict = {}
    protected_count = 0

    def __init__(self):
        self.calls: list[str] = []

    def translate(self, text, src_lang, tgt_lang="en"):
        self.calls.append(text)
        return "\n".join(f"EN:{line}" for line in text.split("\n"))

    def reset_protected_count(self):
        self.protected_count = 0


def _write(tmp_path, name, payload):
    path = tmp_path / name
    path.write_bytes(payload)
    return path


def _parse(path):
    return etree.parse(str(path)).getroot()


def _find(root, localname):
    # isinstance guard: root.iter() also yields comments/PIs, whose .tag is a callable
    # that etree.QName rejects.
    return [e for e in root.iter() if isinstance(e.tag, str) and etree.QName(e).localname == localname]


# ──────────────────────────────────────────────────────────────────────────────
# normalize_output_mode
# ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "raw,expected",
    [
        (None, OUTPUT_MODE_REPLACE),
        ("", OUTPUT_MODE_REPLACE),
        ("   ", OUTPUT_MODE_REPLACE),
        ("replace", OUTPUT_MODE_REPLACE),
        ("APPEND", OUTPUT_MODE_APPEND),
        ("  Append  ", OUTPUT_MODE_APPEND),
    ],
)
def test_normalize_output_mode_accepts_the_documented_spellings(raw, expected):
    assert normalize_output_mode(raw) == expected


def test_normalize_output_mode_degrades_loudly_rather_than_raising(caplog):
    """A typo in config.txt or an env var must not take a batch run down mid-corpus.

    The effective mode is recorded in paradata and in the document record either way,
    so degrading is safe; degrading *silently* would not be.
    """
    with caplog.at_level(logging.WARNING, logger="utils"):
        assert normalize_output_mode("apend") == DEFAULT_OUTPUT_MODE
    assert "apend" in caplog.text


# ──────────────────────────────────────────────────────────────────────────────
# Metadata — the actual replace/append question
# ──────────────────────────────────────────────────────────────────────────────


def test_replace_mode_is_unchanged_and_is_the_default(tmp_path):
    """The regression floor: default behaviour must be identical to before the switch."""
    src = _write(tmp_path, "in.xml", _METADATA_XML)
    for mode in (None, OUTPUT_MODE_REPLACE):
        out = tmp_path / f"out-{mode}.xml"
        process_metadata_xml(
            src,
            out,
            _XPATHS,
            _StubTranslator(),
            "cs",
            "en",
            **({} if mode is None else {"output_mode": mode}),
        )
        root = _parse(out)
        nazev = _find(root, "nazev")
        assert len(nazev) == 1, "replace must not add elements"
        assert nazev[0].text == "EN:Davle - kultovni areal"
        assert nazev[0].get(XML_LANG) is None, "replace must not invent language markers"


def test_append_keeps_the_source_and_labels_both_halves(tmp_path):
    """The headline behaviour: the Czech survives, and the pair is self-describing."""
    src = _write(tmp_path, "in.xml", _METADATA_XML)
    out = tmp_path / "out.xml"
    process_metadata_xml(src, out, _XPATHS, _StubTranslator(), "cs", "en", output_mode=OUTPUT_MODE_APPEND)

    root = _parse(out)
    nazev = _find(root, "nazev")
    assert len(nazev) == 2, "append must emit a sibling, not overwrite"

    czech, english = nazev
    assert czech.text == "Davle - kultovni areal", "the source text must be untouched"
    assert czech.get(XML_LANG) == "cs", "the source half must be labelled too"
    assert english.text == "EN:Davle - kultovni areal"
    assert english.get(XML_LANG) == "en"
    assert english.tag == czech.tag, "same tag, distinguished by xml:lang (AMCR's own shape)"

    # The sibling lands immediately after its source, not at the end of the parent.
    assert czech.getnext() is english


def test_append_copies_attributes_so_the_translation_stays_attributable(tmp_path):
    """An `id="HES-…"` identifies the CONCEPT, so the English label belongs under it."""
    payload = f"""<?xml version="1.0" encoding="utf-8"?>
<amcr:amcr xmlns:amcr="{AMCR_NS}">
  <amcr:popis id="HES-001122">Benediktinsky klaster.</amcr:popis>
</amcr:amcr>
""".encode()
    src = _write(tmp_path, "attr.xml", payload)
    out = tmp_path / "attr-out.xml"
    process_metadata_xml(
        src,
        out,
        ["//amcr:amcr/amcr:popis"],
        _StubTranslator(),
        "cs",
        "en",
        output_mode=OUTPUT_MODE_APPEND,
    )
    popis = _find(_parse(out), "popis")
    assert len(popis) == 2
    assert popis[1].get("id") == "HES-001122"
    assert popis[1].get(XML_LANG) == "en"


def test_append_is_idempotent(tmp_path):
    """Re-running must not stack a second English sibling, and must not re-translate.

    Replace mode has no equivalent guard — it re-translates English into English and
    nothing notices. Append earns one for free from the marker it already writes.
    """
    src = _write(tmp_path, "in.xml", _METADATA_XML)
    first = tmp_path / "pass1.xml"
    process_metadata_xml(src, first, _XPATHS, _StubTranslator(), "cs", "en", output_mode=OUTPUT_MODE_APPEND)

    second_translator = _StubTranslator()
    second = tmp_path / "pass2.xml"
    process_metadata_xml(first, second, _XPATHS, second_translator, "cs", "en", output_mode=OUTPUT_MODE_APPEND)

    assert second_translator.calls == [], "a second pass must not call the backend at all"
    root = _parse(second)
    assert len(_find(root, "nazev")) == 2, "no duplicate siblings on re-run"
    assert len(_find(root, "popis")) == 2


def test_append_leaves_untargeted_controlled_vocabulary_alone(tmp_path):
    """Only the XPath targets are touched; thesaurus-backed fields keep their own lang."""
    src = _write(tmp_path, "in.xml", _METADATA_XML)
    out = tmp_path / "out.xml"
    process_metadata_xml(src, out, _XPATHS, _StubTranslator(), "cs", "en", output_mode=OUTPUT_MODE_APPEND)
    okres = _find(_parse(out), "okres")
    assert len(okres) == 1
    assert okres[0].text == "Praha-zapad"
    assert okres[0].get(XML_LANG) == "cs"


def test_output_mode_reaches_the_document_record(tmp_path):
    """A consumer holding the artifact must be able to tell which contract produced it."""

    for mode in (OUTPUT_MODE_REPLACE, OUTPUT_MODE_APPEND):
        doc = {}
        src = _write(tmp_path, f"rec-{mode}.xml", _METADATA_XML)
        process_metadata_xml(
            src,
            tmp_path / f"rec-out-{mode}.xml",
            _XPATHS,
            _StubTranslator(),
            "cs",
            "en",
            facts=doc,
            output_mode=mode,
        )
        assert doc["output_mode"] == mode
