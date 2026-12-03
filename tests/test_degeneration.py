"""tests/test_degeneration.py — degenerate backend output: detect, re-request, flag, re-run, keep source.

The 2026-09-26 refresh of `data_samples/` (commit 8522167, "TODO: fix alto alignment")
is the specification for this file. Against the public LINDAT endpoint roughly a third
of all replies came back HTTP 200 as one Czech word repeated up to ~150 times:

    Záchranný archeologický výzkum  →  pravidla pravidla pravidla … (×150)

for headings and whole sentences alike, on the ALTO and the metadata path alike, and
nondeterministically — the same field was garbage in one run and correct in the next.
Nothing looked at reply content, so the garbage reached the XML and the QA log, and,
through the page-batched ALTO line anchors (never logged), the word-to-box alignment
of every block on the page: 2489 blanked `String`s where the June sample had 224.

What is asserted here, layer by layer:

* **The detector** (`processors/quality.py`) flags the observed shapes and passes real
  translations — including the odd-but-genuine ones from the June log.
* **The LINDAT client** re-requests a degenerate reply and gives up with the per-segment
  `DegenerateTranslationError`, never with garbage.
* **The batch mapper** trusts a batched reply only if every item is plausible.
* **The documents** — a flagged segment is re-run at the end of the same document and
  logged `rerun`; one that never recovers keeps its source and is logged `untranslated`;
  the CSV is in document order either way.
"""

from __future__ import annotations

import contextlib
import csv
import io
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from lxml import etree

import processors.translator as translator_module
from atrium_limits import ContentLimitError
from processors.ct2_translator import CT2Translator
from processors.limit_notes import collecting
from processors.llm_translator import LLMTranslator
from processors.quality import degeneration_reason, mixed_script_word
from processors.translator import DegenerateTranslationError, LindatTranslator, TranslationError
from utils import (
    OUTPUT_MODE_APPEND,
    STATUS_APPROX,
    STATUS_OK,
    STATUS_RERUN,
    STATUS_UNTRANSLATED,
    BatchFallbackCounter,
    _retrying,
    _translate_items,
    process_alto_xml,
    process_metadata_xml,
)

LOOP = " ".join(["pravidla"] * 150)

# ──────────────────────────────────────────────────────────────────────────────
# The detector
# ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "source,translated,fragment",
    [
        ("Záchranný archeologický výzkum", LOOP, "runaway length"),
        ("Vojtěch Marek", "pravidla pravidla", "repetition loop"),
        ("Vraní, ČOV a kanalizace", "pravidla pravidla pravidla pravidla", "repetition loop"),
        ("Popis nálezu", "the rules of the rules of the rules of the rules of", "repetition loop"),
        ("Nálezová zpráva", "", "empty translation"),
        ("Nálezová zpráva", "   ", "empty translation"),
        (
            "Předložená práce vznikla tvůrčím zpracováním výsledků archeologického výzkumu a je tedy chráněna",
            "Yes.",
            "truncated",
        ),
        (
            "a b c d e f g h i j k l",
            "rules x rules y rules z rules w rules v rules",
            "repetition loop",
        ),
    ],
)
def test_detector_flags_the_observed_failure_shapes(source, translated, fragment):
    reason = degeneration_reason(source, translated)
    assert reason is not None and fragment in reason


@pytest.mark.parametrize(
    "source,translated",
    [
        # Real June v0.5.0 LINDAT output, odd ones included — the guard must not be a style judge.
        ("Vedoucí archeologického výzkumu:", "Head of Archaeological Research:"),
        ("Vraní 37", "Crow Crow 37"),
        ("parc. č. 41/1, 41/5, 41/11, 42,137/1", "parc. Nos. 41/1, 41/5, 41/11, 42,137/1"),
        ("Mgr. Bohumil Sýkora", "Mgr. Bohumil Sýkora"),
        ("2014", "2014"),
        ("zákona).", "law)."),
        # Repetition that is in the source is not a loop.
        ("Úvod . . . . . . . . . . 3", "Introduction . . . . . . . . . . 3"),
        ("0 0 0 0 0 0", "0 0 0 0 0 0"),
        ("kostel kostel kostel kostel", "church church church church"),
        # A one-word vocabulary term restored as a phrase.
        ("kostel", "parish church of St. James the Greater"),
        # Punctuation-only sources have no wording to loop on (found by the offline
        # end-to-end run: a "— . ." line echoed back token for token).
        ("•", ""),
        ("— . .", "—~mt .~mt .~mt"),
        ("", ""),
    ],
)
def test_detector_passes_real_translations(source, translated):
    assert degeneration_reason(source, translated) is None


# One wrong token is a failure no length or repetition rule sees: the self-hosted EuroLLM run
# of 2026-09-28 wrote "Ostrůв" (Latin "Ostr", "ů", Cyrillic "в") for "Ostrov". The escapes below
# keep the look-alikes visible in the source file.
@pytest.mark.parametrize(
    "source,translated,word",
    [
        ("Ostrov u Znojma", "Ostrůв near Znojmo", "Ostrůв"),
        # A Cyrillic "о" inside a Latin word, and a Latin "O" inside a Cyrillic one.
        ("Roman Novák", "Rоman Novák", "Rоman"),
        ("Ostrov", "Oстров", "Oстров"),
        # A decomposed "ů" (u + combining ring) must not split the word in two.
        ("Ostrov u Znojma", "Ostrůв near Znojmo", "Ostrůв"),
    ],
)
def test_detector_flags_a_word_that_mixes_latin_and_cyrillic(source, translated, word):
    assert mixed_script_word(translated, source) == word
    reason = degeneration_reason(source, translated)
    assert reason is not None and "mixed-script" in reason and repr(word) in reason


@pytest.mark.parametrize(
    "source,translated",
    [
        # Two scripts in a row are two words, joined by whatever separates them.
        ("Kyjev", "Kyiv/Київ"),
        ("Soubor PDF", "PDF-файл"),
        ("Soubor PDF", "Файл PDF"),
        ("Soubor PDF", "Файл (PDF)"),
        # A Cyrillic target is not a mix.
        ("Ostrov u Znojma", "Острів біля Зноймо"),
        # Greek and the like are archaeology, not look-alikes (only Latin and Cyrillic are compared).
        ("α-křemen", "α-quartz"),
        ("ΔT", "ΔT"),
        ("Datování", "ΔT dating"),
        # A decomposed letter inside a pure-script word.
        ("Ostrov", "Ostrů"),
        # The word is already in the source: not the model's doing, composed or decomposed.
        ("Rоman Novák", "Rоman Novák"),
        ("Ostrůв u Znojma", "Ostrůв near Znojmo"),
    ],
)
def test_detector_leaves_mixed_script_text_that_is_not_one_word(source, translated):
    assert mixed_script_word(translated, source) is None
    assert degeneration_reason(source, translated) is None


def test_the_rows_of_the_sample_logs_pass():
    """Every logged row of `data_samples/` is a translation the detector accepts.

    The detector was calibrated on 1,000+ rows of real output (the AMČR samples' logs of
    2026-09-26 to 09-28): every row but the self-hosted EuroLLM run's "Ostrůв" (Cyrillic "в")
    passed, and that row is kept below as its own test. Those logs left the repository with the
    AMČR records (atrium-project#16); the invented samples' logs that replaced them must pass too.
    A row the detector rejects is a false flag, or a bad reply that was logged `ok`.
    """
    rows = 0
    flagged = []
    for log in sorted((Path(__file__).resolve().parent.parent / "data_samples").rglob("*_log.csv")):
        with log.open(encoding="utf-8", newline="") as fh:
            for _file, _page, _line, source, translated, status in list(csv.reader(fh))[1:]:
                rows += 1
                if status == STATUS_UNTRANSLATED:
                    continue  # no translation to judge
                reason = degeneration_reason(source, translated)
                if reason:
                    flagged.append((log.name, source, reason))
    assert rows > 0, "the shipped sample logs are what this checks"
    assert flagged == [], flagged


# The row as the EuroLLM run logged it (a ct2 sample log, removed with the AMČR records in atrium-project#16).
def test_the_logged_ostrov_row_is_flagged():
    source = "Davle - kultovní areál 1 - klášter sv. Jana Křtitele na Ostrově"
    translated = "Davle - ritual site 1 - St. John's Convent on Ostr\u016f\u0432 (Island)"
    assert "mixed-script" in degeneration_reason(source, translated)


# ──────────────────────────────────────────────────────────────────────────────
# LINDAT: re-request, then give up per segment
# ──────────────────────────────────────────────────────────────────────────────


def _http(text):
    response = MagicMock()
    response.status_code = 200
    response.text = text
    return response


@pytest.fixture
def lindat():
    with patch.object(LindatTranslator, "_fetch_models", return_value=["cs-en"]):
        t = LindatTranslator()
    t._throttle = MagicMock()
    return t


@patch("processors.translator.requests.post")
def test_lindat_re_requests_a_degenerate_reply(mock_post, lindat):
    mock_post.side_effect = [_http(LOOP), _http("Rescue archaeological research")]
    assert lindat.translate("Záchranný archeologický výzkum", "cs", "en") == "Rescue archaeological research"
    assert mock_post.call_count == 2


@patch("processors.translator.requests.post")
def test_lindat_gives_up_with_the_per_segment_error(mock_post, lindat):
    mock_post.return_value = _http(LOOP)
    with pytest.raises(DegenerateTranslationError, match="degenerate output"):
        lindat.translate("Záchranný archeologický výzkum", "cs", "en")
    assert mock_post.call_count == 1 + translator_module._GUARD_RETRIES
    # Callers that only know the base class still fail loudly.
    assert issubclass(DegenerateTranslationError, TranslationError)


@patch("processors.translator.requests.post")
def test_lindat_checks_every_line_of_a_batched_reply(mock_post, lindat):
    """One looping line among clean ones is enough to re-request the batch."""
    source = "Nálezová zpráva\nVojtěch Marek\nObjednatel:"
    mock_post.side_effect = [
        _http("Excavation report\npravidla pravidla\nOrderer:"),
        _http("Excavation report\nVojtěch Marek\nOrderer:"),
    ]
    assert lindat.translate(source, "cs", "en") == "Excavation report\nVojtěch Marek\nOrderer:"
    assert mock_post.call_count == 2


def test_placeholder_scrub_never_eats_a_line_break():
    """`\\s+` before punctuation used to merge two batch items into one line."""
    cleaned = LindatTranslator._scrub_placeholder_fragments("first Xtermzzz7z\n, second")
    assert cleaned.count("\n") == 1


def test_fuzzy_sentinel_match_does_not_span_lines():
    fuzzy = LindatTranslator._tag_fuzzy_re(0)
    assert fuzzy.search("X t e r m z z z 0 z") is not None
    assert fuzzy.search("Xtermzzz0\nz") is None


# ──────────────────────────────────────────────────────────────────────────────
# LLM / CT2 guards
# ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("guard", [LLMTranslator._guard_output, CT2Translator._guard])
def test_backend_guards_reject_a_loop_the_ratio_cannot_see(guard):
    # 29 chars for a 37-char source: well inside the length ratio, still a loop.
    with pytest.raises(DegenerateTranslationError, match="repetition loop"):
        guard("Záchranný archeologický výzkum v obci", "rules rules rules rules rules")


@pytest.mark.parametrize("guard", [LLMTranslator._guard_output, CT2Translator._guard])
def test_backend_guards_reject_a_word_that_mixes_latin_and_cyrillic(guard):
    # Well inside the length ratio, no repetition: one wrong token ("в" is Cyrillic).
    source = "Ostrov u Znojma byl osídlen v době bronzové"
    with pytest.raises(DegenerateTranslationError, match="mixed-script"):
        guard(source, "The Ostrůв near Znojmo was settled in the Bronze Age")
    guard(source, "The island near Znojmo was settled in the Bronze Age")


@pytest.mark.parametrize("guard", [LLMTranslator._guard_output, CT2Translator._guard])
def test_backend_guards_raise_the_per_segment_error_for_ratio_failures(guard):
    with pytest.raises(DegenerateTranslationError, match="length ratio"):
        guard("Stručný popis nálezu.", "word " * 200)


# ──────────────────────────────────────────────────────────────────────────────
# The batch mapper
# ──────────────────────────────────────────────────────────────────────────────


class _Backend:
    """Test double: `EN:`-prefixes each line; subclasses decide when to misbehave."""

    name = "lindat"
    vocabulary: dict = {}
    protected_count = 0

    def __init__(self):
        self.calls: list[str] = []

    def reset_protected_count(self):
        self.protected_count = 0

    def good(self, text):
        return "\n".join(f"EN:{line}" if line.strip() else line for line in text.split("\n"))

    def translate(self, text, src_lang, tgt_lang="en"):
        self.calls.append(text)
        return self.good(text)


class _ShiftingBackend(_Backend):
    """Keeps the line count of a batch but piles line 1+2 into slot 1 and blanks slot 2."""

    def translate(self, text, src_lang, tgt_lang="en"):
        self.calls.append(text)
        lines = text.split("\n")
        if len(lines) >= 3:
            return "\n".join([f"EN:{lines[0]} EN:{lines[1]}", ""] + [f"EN:{x}" for x in lines[2:]])
        return self.good(text)


class _AlwaysLooping(_Backend):
    def translate(self, text, src_lang, tgt_lang="en"):
        self.calls.append(text)
        return "\n".join(LOOP for _ in text.split("\n"))


class _FlakyBackend(_Backend):
    """Loops on the first `fail_times` requests for each distinct text, then recovers.

    That is the observed failure: nondeterministic, and cured by asking again later.
    """

    def __init__(self, fail_times=1, only=None, spoil=None):
        super().__init__()
        self.fail_times = fail_times
        self.only = only
        self.spoil = spoil  # reply -> reply, instead of the loop (e.g. one wrong token)
        self.seen: dict[str, int] = {}

    def translate(self, text, src_lang, tgt_lang="en"):
        self.calls.append(text)
        self.seen[text] = self.seen.get(text, 0) + 1
        eligible = self.only is None or self.only(text)
        if eligible and self.seen[text] <= self.fail_times:
            if self.spoil:
                return self.spoil(self.good(text))
            return "\n".join(LOOP for _ in text.split("\n"))
        return self.good(text)


def test_batch_with_a_shifted_mapping_is_not_trusted():
    counter = BatchFallbackCounter()
    texts = ["jedna dva", "tri ctyri", "pet"]
    results, failed = _translate_items(_ShiftingBackend(), texts, "cs", "en", counter)
    assert results == ["EN:jedna dva", "EN:tri ctyri", "EN:pet"]
    assert failed == set()
    assert counter.fallback_implausible == 1 and counter.items_retried == 3


def test_batch_items_that_stay_degenerate_are_returned_as_failed():
    counter = BatchFallbackCounter()
    results, failed = _translate_items(_AlwaysLooping(), ["jedna dva", "", "tri"], "cs", "en", counter)
    assert results == ["", "", ""]
    assert failed == {0, 2}, "blank inputs are never flagged"


def test_batch_degenerate_error_falls_back_per_item():
    class _RaisesOnBatch(_Backend):
        def translate(self, text, src_lang, tgt_lang="en"):
            self.calls.append(text)
            if "\n" in text:
                raise DegenerateTranslationError("loop")
            return self.good(text)

    counter = BatchFallbackCounter()
    results, failed = _translate_items(_RaisesOnBatch(), ["jedna", "dva"], "cs", "en", counter)
    assert results == ["EN:jedna", "EN:dva"] and not failed
    assert counter.fallback_implausible == 1


def test_transport_failure_in_the_per_item_loop_still_skips_the_file():
    class _Down(_Backend):
        def translate(self, text, src_lang, tgt_lang="en"):
            raise TranslationError("HTTP 503 after 5 attempts")

    with pytest.raises(TranslationError, match="503"):
        _translate_items(_Down(), ["jedna", "dva"], "cs", "en", BatchFallbackCounter())


# ──────────────────────────────────────────────────────────────────────────────
# ALTO documents
# ──────────────────────────────────────────────────────────────────────────────

ALTO_NS = "http://www.loc.gov/standards/alto/ns-v3#"

_ALTO = f"""<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="{ALTO_NS}"><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace>
<TextBlock ID="B1" LANG="cs">
  <TextLine ID="B1L1"><String CONTENT="Záchranný" HPOS="1" WIDTH="9"/><String CONTENT="archeologický" HPOS="11" WIDTH="9"/></TextLine>
  <TextLine ID="B1L2"><String CONTENT="výzkum" HPOS="1" WIDTH="9"/><String CONTENT="Vraní" HPOS="11" WIDTH="9"/></TextLine>
  <TextLine ID="B1L3"><String CONTENT="ČOV" HPOS="1" WIDTH="9"/><String CONTENT="kanalizace" HPOS="11" WIDTH="9"/></TextLine>
</TextBlock>
<TextBlock ID="B2" LANG="cs">
  <TextLine ID="B2L1"><String CONTENT="Nálezová" HPOS="1" WIDTH="9"/><String CONTENT="zpráva" HPOS="11" WIDTH="9"/></TextLine>
  <TextLine ID="B2L2"><String CONTENT="Vojtěch" HPOS="1" WIDTH="9"/><String CONTENT="Marek" HPOS="11" WIDTH="9"/></TextLine>
</TextBlock>
</PrintSpace></Page></Layout></alto>
""".encode()


@pytest.fixture(autouse=True)
def _no_cooldown(monkeypatch):
    monkeypatch.setenv("TRANSLATION_RERUN_DELAY_S", "0")
    monkeypatch.setenv("TRANSLATION_RERUN_ROUNDS", "1")


_BLOCK_TEXTS = {"Záchranný archeologický výzkum Vraní ČOV kanalizace", "Nálezová zpráva Vojtěch Marek"}


def _is_block_request(text):
    """True for a block request, single or page-batched (every line is a whole block)."""
    return all(line in _BLOCK_TEXTS for line in text.split("\n"))


def _run_alto(tmp_path, backend, **kwargs):
    src = tmp_path / "doc.alto.xml"
    src.write_bytes(_ALTO)
    out = tmp_path / "doc_en.alto.xml"
    buffer = io.StringIO()
    process_alto_xml(src, out, backend, "cs", "en", csv_writer=csv.writer(buffer), **kwargs)
    root = etree.parse(str(out)).getroot()
    strings = root.findall(f".//{{{ALTO_NS}}}String")
    rows = list(csv.reader(io.StringIO(buffer.getvalue())))
    return root, strings, rows


def test_alto_healthy_backend_is_ok_throughout(tmp_path):
    _, strings, rows = _run_alto(tmp_path, _Backend())
    assert {r[5] for r in rows} == {STATUS_OK}
    assert all(s.get("CONTENT") for s in strings), "no String is blanked"


def test_alto_flaky_backend_is_recovered_by_the_end_of_document_rerun(tmp_path, caplog):
    # Every block request loops the first time it is seen — in the batch, and again
    # in the per-item fallback — so both blocks are flagged and only the re-run helps.
    backend = _FlakyBackend(fail_times=1, only=_is_block_request)
    with caplog.at_level(logging.WARNING, logger="utils"):
        root, strings, rows = _run_alto(tmp_path, backend)

    assert b"pravidla" not in etree.tostring(root)
    assert all(s.get("CONTENT") for s in strings)
    assert [s.get("CONTENT") for s in strings[:2]] == ["EN:Záchranný", "archeologický"]
    # Document order, even though every block was finalised after the re-run.
    assert [r[2] for r in rows] == ["B1L1", "B1L2", "B1L3", "B2L1", "B2L2"]
    assert {r[5] for r in rows} == {STATUS_RERUN}
    assert "flagged during processing" in caplog.text
    assert "0 segment(s) left untranslated" not in caplog.text


def test_alto_block_that_never_recovers_keeps_its_source(tmp_path, caplog):
    source_content = [s.get("CONTENT") for s in etree.fromstring(_ALTO).iter(f"{{{ALTO_NS}}}String")]
    with caplog.at_level(logging.WARNING, logger="utils"):
        root, strings, rows = _run_alto(tmp_path, _AlwaysLooping())

    assert [s.get("CONTENT") for s in strings] == source_content, "never blanked, never garbage"
    assert [b.get("LANG") for b in root.iter(f"{{{ALTO_NS}}}TextBlock")] == ["cs", "cs"], "still Czech"
    assert all(r[4] == "" and r[5] == STATUS_UNTRANSLATED for r in rows)
    assert "left untranslated (source text kept)" in caplog.text


def test_alto_rerun_can_be_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("TRANSLATION_RERUN_ROUNDS", "0")
    backend = _FlakyBackend(fail_times=1, only=_is_block_request)
    _, _, rows = _run_alto(tmp_path, backend)
    assert {r[5] for r in rows} == {STATUS_UNTRANSLATED}


def test_alto_recovered_block_with_unusable_anchors_reports_the_alignment(tmp_path):
    """`approx_alignment` outranks `rerun`: the reviewer needs to know the split is by word count.
    A direct call with no limit collector open; in a run, the note fails the job (below)."""
    _, strings, rows = _run_alto(tmp_path, _FlakyBackend(fail_times=1))
    assert all(s.get("CONTENT") for s in strings)
    assert {r[5] for r in rows} == {STATUS_APPROX}


def test_alto_flagged_anchor_is_recovered_by_the_rerun(tmp_path):
    # Each anchor loops in the page batch and in its first per-item request, and
    # succeeds when the re-run asks again.
    backend = _FlakyBackend(fail_times=1, only=lambda text: not _is_block_request(text))
    _, strings, rows = _run_alto(tmp_path, backend)
    assert all(s.get("CONTENT") for s in strings)
    assert {r[5] for r in rows} == {STATUS_RERUN}


def test_alto_unusable_anchors_fall_back_to_word_count_placement(tmp_path):
    """Blocks fine, every line anchor looping — the old aligner would starve or flood lines. A direct
    call with no limit collector open; in a run, the note fails the job (below)."""
    # Block requests (single or batched) succeed; every anchor request — batched per
    # page or one line at a time — loops.
    backend = _FlakyBackend(fail_times=99, only=lambda text: not _is_block_request(text))

    _, strings, rows = _run_alto(tmp_path, backend)
    assert all(s.get("CONTENT") for s in strings), "every String keeps a word"
    assert [len(r[4].split()) for r in rows] == [2, 2, 2, 2, 2]
    assert {r[5] for r in rows} == {STATUS_APPROX}


@pytest.mark.parametrize(
    "backend",
    [
        _FlakyBackend(fail_times=1),
        _FlakyBackend(fail_times=99, only=lambda text: not _is_block_request(text)),
    ],
    ids=["recovered-block", "anchors-never-usable"],
)
def test_alto_lines_placed_approximately_fail_the_job_without_fast_align(tmp_path, backend):
    """D13 (atrium-project#84): exact placement was asked for (no --fast-align), and a line whose own
    translation could not anchor its words even after the re-run had them spread by word count,
    marked `approx_alignment` in the log, in a job that succeeded. In a run (a limit collector open,
    as `main` and the service open one) the job now fails, as for a line kept in the source language."""
    with collecting(), pytest.raises(ContentLimitError, match="placed approximately"):
        _run_alto(tmp_path, backend)


def test_alto_append_rerun_writes_alternatives_not_content(tmp_path):
    backend = _FlakyBackend(fail_times=1, only=_is_block_request)
    root, strings, rows = _run_alto(tmp_path, backend, output_mode=OUTPUT_MODE_APPEND)
    assert strings[0].get("CONTENT") == "Záchranný"
    alternative = strings[0].find(f"{{{ALTO_NS}}}ALTERNATIVE")
    assert alternative is not None and alternative.text == "EN:Záchranný"
    assert alternative.get("PURPOSE") == "translation:en"
    assert {r[5] for r in rows} == {STATUS_RERUN}


def test_alto_append_untranslated_block_gets_no_alternative(tmp_path):
    root, strings, _ = _run_alto(tmp_path, _AlwaysLooping(), output_mode=OUTPUT_MODE_APPEND)
    assert root.find(f".//{{{ALTO_NS}}}ALTERNATIVE") is None


# ──────────────────────────────────────────────────────────────────────────────
# A column whose block translation merged repeated cells (page 76 of the sample)
# ──────────────────────────────────────────────────────────────────────────────
#
# The 2026-09-26 append sample, the first with a complete log, had 2095 rows all `ok`
# — seven of them with source text and no translation. All seven were on page 76, in
# two table columns: 42 one-number lines came back as 39 numbers (`…76 69 76 56 57 56
# 56…` → `…76 69 56 57 56…`). A split can only cut the block translation, never insert
# into it, so from the first merged cell on every line showed its neighbour's number
# and the last lines none. Each line's own translation (`76` → `76`) was right.

_CELLS = ["12", "76", "76", "56", "97"]
_COLUMN = (
    f"""<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="{ALTO_NS}"><Layout><Page ID="P1" WIDTH="1000" HEIGHT="1000"><PrintSpace>
<TextBlock ID="C1" LANG="cs">"""
    + "".join(
        f'<TextLine ID="C1L{i}"><String CONTENT="{cell}" HPOS="1" WIDTH="9"/></TextLine>'
        for i, cell in enumerate(_CELLS, 1)
    )
    + "</TextBlock></PrintSpace></Page></Layout></alto>"
).encode()
_COLUMN_BLOCK = " ".join(_CELLS)


class _MergingBackend(_Backend):
    """Translates the column's block text with one repeated cell merged; *loop_cell* loops."""

    def __init__(self, loop_cell=None):
        super().__init__()
        self.loop_cell = loop_cell

    def translate(self, text, src_lang, tgt_lang="en"):
        self.calls.append(text)
        out = []
        for line in text.split("\n"):
            if line == _COLUMN_BLOCK:
                out.append("EN:12 76 56 97")  # 4 words for 5 lines
            elif line == self.loop_cell:
                out.append(LOOP)
            else:
                out.append(self.good(line))
        return "\n".join(out)


def _run_column(tmp_path, backend, **kwargs):
    src = tmp_path / "column.alto.xml"
    src.write_bytes(_COLUMN)
    out = tmp_path / "column_en.alto.xml"
    buffer = io.StringIO()
    process_alto_xml(src, out, backend, "cs", "en", csv_writer=csv.writer(buffer), **kwargs)
    strings = etree.parse(str(out)).getroot().findall(f".//{{{ALTO_NS}}}String")
    return strings, list(csv.reader(io.StringIO(buffer.getvalue())))


def test_alto_column_with_merged_cells_keeps_every_cell_on_its_own_line(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="utils"):
        strings, rows = _run_column(tmp_path, _MergingBackend())

    assert [s.get("CONTENT") for s in strings] == ["EN:12", "EN:76", "EN:76", "EN:56", "EN:97"]
    assert [r[4] for r in rows] == ["EN:12", "EN:76", "EN:76", "EN:56", "EN:97"], "no shift, no blank line"
    assert {r[5] for r in rows} == {STATUS_OK}
    assert "1 block(s) came back with fewer words than lines of text" in caplog.text
    assert "5 line(s) took their own line translation, 0 kept their source text" in caplog.text


def test_alto_column_cell_without_a_usable_translation_keeps_its_source(tmp_path):
    strings, rows = _run_column(tmp_path, _MergingBackend(loop_cell="56"))

    assert [s.get("CONTENT") for s in strings] == ["EN:12", "EN:76", "EN:76", "56", "EN:97"]
    assert [r[5] for r in rows] == [STATUS_OK, STATUS_OK, STATUS_OK, STATUS_UNTRANSLATED, STATUS_OK]
    assert rows[3][3:5] == ["56", ""], "the log says so instead of carrying a silent blank"


def test_alto_append_column_cell_without_a_usable_translation_gets_no_alternative(tmp_path):
    strings, _ = _run_column(tmp_path, _MergingBackend(loop_cell="56"), output_mode=OUTPUT_MODE_APPEND)

    assert [s.get("CONTENT") for s in strings] == _CELLS, "append never touches CONTENT"
    alternatives = [s.find(f"{{{ALTO_NS}}}ALTERNATIVE") for s in strings]
    assert [a.text if a is not None else None for a in alternatives] == ["EN:12", "EN:76", "EN:76", None, "EN:97"]


def test_alto_fast_align_flags_a_column_with_merged_cells(tmp_path):
    """No line translations with --fast-align: the split stays, but no line claims to be `ok`.
    Approximate placement is the method --fast-align chooses, so a run does not fail on it (the
    limit collector is open, as in `main` and the service)."""
    backend = _MergingBackend()
    with collecting() as notes:
        _, rows = _run_column(tmp_path, backend, line_anchors=False)
    assert notes.as_list() == []

    assert {r[5] for r in rows} == {STATUS_APPROX}
    assert rows[-1][4] == "", "the missing word still leaves a line empty"
    assert not any(call in _CELLS for call in backend.calls), "no per-line requests are made"


def test_alto_column_translated_in_full_is_split_as_before(tmp_path, caplog):
    """Enough words for every line: the ordinary block split, no line-by-line placement."""
    with caplog.at_level(logging.WARNING, logger="utils"):
        strings, rows = _run_column(tmp_path, _Backend())

    assert [s.get("CONTENT") for s in strings] == ["EN:12", "76", "76", "56", "97"], "the block's own words"
    assert {r[5] for r in rows} == {STATUS_OK}
    assert "fewer words than lines" not in caplog.text


# ──────────────────────────────────────────────────────────────────────────────
# Metadata documents
# ──────────────────────────────────────────────────────────────────────────────

AMCR_NS = "https://api.aiscr.cz/schema/amcr/2.2/"
_META = f"""<?xml version="1.0" encoding="utf-8"?>
<amcr:amcr xmlns:amcr="{AMCR_NS}">
  <amcr:nazev>Davle - kultovní areál 1</amcr:nazev>
  <amcr:popis>Benediktinský klášter vznikl kolem r. 1000.</amcr:popis>
</amcr:amcr>
""".encode()
_XPATHS = ["//amcr:amcr/amcr:nazev", "//amcr:amcr/amcr:popis"]


def _run_meta(tmp_path, backend, **kwargs):
    src = tmp_path / "rec.xml"
    src.write_bytes(_META)
    out = tmp_path / "rec_en.xml"
    buffer = io.StringIO()
    process_metadata_xml(src, out, _XPATHS, backend, "cs", "en", csv_writer=csv.writer(buffer), **kwargs)
    root = etree.parse(str(out)).getroot()
    rows = list(csv.reader(io.StringIO(buffer.getvalue())))
    return root, rows


def _texts(root, name):
    return [e.text for e in root.iter(f"{{{AMCR_NS}}}{name}")]


def test_metadata_flagged_field_is_recovered_by_the_rerun(tmp_path):
    backend = _FlakyBackend(fail_times=1, only=lambda text: text.startswith("Davle"))
    root, rows = _run_meta(tmp_path, backend)
    assert _texts(root, "nazev") == ["EN:Davle - kultovní areál 1"]
    assert [r[5] for r in rows] == [STATUS_RERUN, STATUS_OK]
    assert [r[2] for r in rows] == _XPATHS, "rows stay in document order"


def test_metadata_field_with_a_mixed_script_word_is_flagged_and_recovered(tmp_path):
    """The failure is one wrong token, not a loop: the same flag, re-run and log row apply."""
    # Every Latin "e" of the first field's reply becomes the Cyrillic "е": "Davlе", "arеál".
    backend = _FlakyBackend(
        fail_times=1,
        only=lambda text: text.startswith("Davle"),
        spoil=lambda reply: reply.replace("e", "\u0435"),
    )
    root, rows = _run_meta(tmp_path, backend)
    assert _texts(root, "nazev") == ["EN:Davle - kultovní areál 1"]
    assert [r[5] for r in rows] == [STATUS_RERUN, STATUS_OK]


def test_metadata_field_that_never_recovers_is_left_untouched(tmp_path):
    backend = _FlakyBackend(fail_times=99, only=lambda text: text.startswith("Davle"))
    root, rows = _run_meta(tmp_path, backend)
    assert _texts(root, "nazev") == ["Davle - kultovní areál 1"]
    assert _texts(root, "popis") == ["EN:Benediktinský klášter vznikl kolem r. 1000."]
    assert rows[0][4] == "" and rows[0][5] == STATUS_UNTRANSLATED


def test_metadata_append_adds_no_sibling_for_an_untranslated_field(tmp_path):
    backend = _FlakyBackend(fail_times=99, only=lambda text: text.startswith("Davle"))
    root, _ = _run_meta(tmp_path, backend, output_mode=OUTPUT_MODE_APPEND)
    assert _texts(root, "nazev") == ["Davle - kultovní areál 1"], "no English sibling carrying garbage"
    assert len(_texts(root, "popis")) == 2


# ──────────────────────────────────────────────────────────────────────────────
# A deterministic backend: the re-run has to decode differently
# ──────────────────────────────────────────────────────────────────────────────
#
# `_FlakyBackend` models LINDAT: nondeterministic, cured by asking again later. A self-hosted
# greedy decode is the opposite — the same request always gets the same reply — so asking again
# cures nothing (translator#4, 2026-09-28). The CT2 backend therefore offers `retrying(round)`,
# which `utils` enters for the end-of-document re-run only.


class _DeterministicBackend(_Backend):
    """Loops on every request made outside ``retrying()``, however often it is repeated.

    Inside ``retrying(n)`` it answers from round ``cure_round`` on, like a wider search that
    finds the sentence the greedy one lost.
    """

    def __init__(self, cure_round=1, only=None):
        super().__init__()
        self.cure_round = cure_round
        self.only = only
        self.round = 0
        self.rounds_entered: list[int] = []

    @contextlib.contextmanager
    def retrying(self, attempt):
        self.rounds_entered.append(attempt)
        self.round = attempt
        try:
            yield
        finally:
            self.round = 0

    def translate(self, text, src_lang, tgt_lang="en"):
        self.calls.append(text)
        eligible = self.only is None or self.only(text)
        if eligible and self.round < self.cure_round:
            return "\n".join(LOOP for _ in text.split("\n"))
        return self.good(text)


class _CannotVary(_DeterministicBackend):
    """The same backend without the hook: what LINDAT, the LLM API and a test double are."""

    retrying = None


def test_a_backend_without_the_hook_is_called_as_before():
    assert isinstance(_retrying(_CannotVary(), 1), contextlib.nullcontext)
    assert isinstance(_retrying(MagicMock(), 1), contextlib.nullcontext), "a mock does not answer for it"
    backend = _DeterministicBackend()
    assert isinstance(_retrying(backend, 0), contextlib.nullcontext), "a first request is never varied"
    with _retrying(backend, 2):
        assert backend.round == 2
    assert backend.rounds_entered == [2] and backend.round == 0


def test_metadata_rerun_enters_the_backends_retry_context_per_round(tmp_path, monkeypatch):
    monkeypatch.setenv("TRANSLATION_RERUN_ROUNDS", "2")
    backend = _DeterministicBackend(cure_round=2)
    root, rows = _run_meta(tmp_path, backend)
    # Two fields, both flagged by the first pass; neither is cured in round 1, both in round 2.
    assert backend.rounds_entered == [1, 1, 2, 2]
    assert _texts(root, "nazev") == ["EN:Davle - kultovní areál 1"]
    assert [r[5] for r in rows] == [STATUS_RERUN, STATUS_RERUN]


def test_metadata_rerun_without_enough_rounds_keeps_the_source(tmp_path):
    # One round (the default) against a backend that is only cured in round 2.
    backend = _DeterministicBackend(cure_round=2)
    root, rows = _run_meta(tmp_path, backend)
    assert backend.rounds_entered == [1, 1]
    assert _texts(root, "nazev") == ["Davle - kultovní areál 1"]
    assert [r[5] for r in rows] == [STATUS_UNTRANSLATED, STATUS_UNTRANSLATED]


def test_a_repeated_identical_request_recovers_nothing_without_the_hook(tmp_path):
    """The failure the hook exists for: same request, same reply, so the re-run is wasted."""
    _, rows = _run_meta(tmp_path, _CannotVary())
    assert [r[5] for r in rows] == [STATUS_UNTRANSLATED, STATUS_UNTRANSLATED]


def test_alto_blocks_are_recovered_by_a_different_decode(tmp_path):
    backend = _DeterministicBackend(cure_round=1, only=_is_block_request)
    root, strings, rows = _run_alto(tmp_path, backend)
    assert b"pravidla" not in etree.tostring(root)
    assert all(s.get("CONTENT") for s in strings)
    assert {r[5] for r in rows} == {STATUS_RERUN}
    # One request per flagged block, none for the line anchors (answered on the first pass).
    assert backend.rounds_entered == [1, 1]
    assert backend.round == 0, "the context is left again"


def test_alto_line_anchors_are_recovered_by_a_different_decode(tmp_path):
    backend = _DeterministicBackend(cure_round=1, only=lambda text: not _is_block_request(text))
    _, strings, rows = _run_alto(tmp_path, backend)
    assert all(s.get("CONTENT") for s in strings)
    assert {r[5] for r in rows} == {STATUS_RERUN}
    assert backend.rounds_entered and set(backend.rounds_entered) == {1}


def test_alto_blocks_stay_as_source_when_the_decode_cannot_vary(tmp_path):
    _, _, rows = _run_alto(tmp_path, _CannotVary(only=_is_block_request))
    assert {r[5] for r in rows} == {STATUS_UNTRANSLATED}


# ──────────────────────────────────────────────────────────────────────────────
# Re-request timing and the per-document count
# ──────────────────────────────────────────────────────────────────────────────
#
# Sequential runs showed every batch's first attempt degenerate and its identical
# re-request succeed — one broken replica behind a round-robin balancer. Waiting
# does not help there; reaching the next replica does. So the first re-request is
# immediate, back-off starts with the second, and the count is reported once per
# document instead of as one warning per reply.


@patch("processors.translator.requests.post")
def test_the_first_re_request_is_immediate(mock_post, lindat):
    mock_post.side_effect = [_http(LOOP), _http("Rescue archaeological research")]
    with patch("processors.translator.time.sleep") as sleep:
        lindat.translate("Záchranný archeologický výzkum", "cs", "en")
    sleep.assert_not_called()
    assert lindat.degenerate_replies == 1


@patch("processors.translator.requests.post")
def test_back_off_starts_with_the_second_re_request(mock_post, lindat):
    mock_post.side_effect = [_http(LOOP), _http(LOOP), _http("Rescue archaeological research")]
    with patch("processors.translator.time.sleep") as sleep:
        lindat.translate("Záchranný archeologický výzkum", "cs", "en")
    assert sleep.call_count == 1
    assert lindat.degenerate_replies == 2
    lindat.reset_degenerate_count()
    assert lindat.degenerate_replies == 0


@patch("processors.translator.requests.post")
def test_a_recovered_reply_is_info_and_a_repeated_one_a_warning(mock_post, lindat, caplog):
    mock_post.side_effect = [_http(LOOP), _http(LOOP), _http("Rescue archaeological research")]
    with caplog.at_level(logging.INFO, logger="processors.translator"):
        lindat.translate("Záchranný archeologický výzkum", "cs", "en")
    levels = [r.levelno for r in caplog.records if "looks degenerate" in r.getMessage()]
    assert levels == [logging.INFO, logging.WARNING]
