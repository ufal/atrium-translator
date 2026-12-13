"""tests/test_degeneration.py — degenerate backend output: detect, re-request, flag, re-run, keep source.

The 2026-09-26 refresh of `data_samples/` (commit 8522167) is the specification for this
file. Against the public LINDAT endpoint roughly a third of all replies came back HTTP 200
as one Czech word repeated up to ~150 times:

    Záchranný archeologický výzkum  →  pravidla pravidla pravidla … (×150)

for headings and whole sentences alike, and nondeterministically — the same field was
garbage in one run and correct in the next. Nothing looked at reply content, so the
garbage reached the XML and the QA log.

What is asserted here, layer by layer:

* **The detector** (`processors/quality.py`) flags the observed shapes and passes real
  translations — including the odd-but-genuine ones from the June log.
* **The LINDAT client** re-requests a degenerate reply and gives up with the per-segment
  `DegenerateTranslationError`, never with garbage.
* **The records** — a flagged field is re-run at the end of the same document and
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
from processors.ct2_translator import CT2Translator
from processors.llm_translator import LLMTranslator
from processors.quality import degeneration_reason, mixed_script_word
from processors.translator import DegenerateTranslationError, LindatTranslator, TranslationError
from utils import (
    OUTPUT_MODE_APPEND,
    STATUS_OK,
    STATUS_RERUN,
    STATUS_UNTRANSLATED,
    _retrying,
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
# Test doubles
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
