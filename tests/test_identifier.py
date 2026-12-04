"""
tests/test_identifier.py – Unit tests for processors/identifier.py.

The module imports fasttext + huggingface_hub at module scope and downloads a
model in ``__init__``; both the download and the FastText loader are patched so
the tests are hermetic (no network, no model file). ``detect`` is then driven
with a mocked model.
"""

from unittest.mock import MagicMock

import pytest

pytest.importorskip("fasttext")
pytest.importorskip("huggingface_hub")

from processors import identifier  # noqa: E402
from processors.identifier import LanguageIdentifier  # noqa: E402


@pytest.fixture
def ident(monkeypatch):
    monkeypatch.setattr(identifier, "hf_hub_download", lambda *a, **k: "dummy-model.bin")
    monkeypatch.setattr(identifier.fasttext, "load_model", lambda *a, **k: MagicMock())
    return LanguageIdentifier()


def test_code_map_iso3_to_iso1():
    assert LanguageIdentifier.CODE_MAP["ces"] == "cs"
    assert LanguageIdentifier.CODE_MAP["deu"] == "de"
    assert LanguageIdentifier.CODE_MAP["eng"] == "en"


def test_detect_maps_iso3_label_to_iso1(ident):
    ident.model.predict.return_value = (["__label__ces_Latn"], [0.99])
    lang, score = ident.detect("nějaký český text")
    assert lang == "cs"
    assert score == pytest.approx(0.99)


def test_detect_unknown_iso3_passes_through(ident):
    ident.model.predict.return_value = (["__label__jpn_Jpan"], [0.80])
    lang, _ = ident.detect("some text")
    assert lang == "jpn"


def test_detect_empty_text_defaults_to_en(ident):
    assert ident.detect("   ") == ("en", 0.0)


def test_detect_model_none_defaults_to_en(ident):
    ident.model = None
    assert ident.detect("text") == ("en", 0.0)


def test_detect_prediction_error_defaults_to_en(ident):
    ident.model.predict.side_effect = RuntimeError("boom")
    assert ident.detect("text") == ("en", 0.0)


# ── candidates(): what the pipeline actually calls ────────────────────────────


def test_candidates_are_ranked_iso1_codes(ident):
    ident.model.predict.return_value = (
        ["__label__ces_Latn", "__label__slk_Latn", "__label__yue_Hant"],
        [0.7, 0.2, 0.05],
    )
    assert ident.candidates("Záchranný archeologický výzkum") == [("cs", 0.7), ("sk", 0.2), ("yue", 0.05)]


def test_candidates_see_letters_only_and_ask_for_top_k(ident):
    ident.model.predict.return_value = (["__label__ces_Latn"], [0.9])
    ident.candidates("Parc. č. 41/1,\n41/5 Vraní", k=3)
    ident.model.predict.assert_called_once_with("parc č vraní", k=3)


def test_candidates_never_invent_a_language(ident):
    """No letters → no candidates (the old detect() said "en")."""
    assert ident.candidates("2014 — 41/11") == []


def test_a_failed_detection_raises_instead_of_falling_back(ident):
    """D13 (atrium-project#84): a failing model, or none, is not "no candidates": the resolver would
    translate the segment from the fallback language as if it had been detected."""
    ident.model.predict.side_effect = RuntimeError("boom")
    with pytest.raises(identifier.LanguageIdentificationError, match="RuntimeError: boom"):
        ident.candidates("nějaký text")
    ident.model = None
    ident.load_error = "OSError: offline"
    with pytest.raises(identifier.LanguageIdentificationError, match="not loaded .OSError: offline"):
        ident.candidates("nějaký text")


def test_nllb_specific_codes_are_mapped():
    assert LanguageIdentifier.to_iso1("__label__lvs_Latn") == "lv"
    assert LanguageIdentifier.to_iso1("ekk_Latn") == "et"
    assert LanguageIdentifier.to_iso1("__label__krc_Cyrl") == "krc", "unmapped codes stay ISO 639-3"


def test_the_hub_download_is_pinned_to_a_revision(monkeypatch):
    """atrium-project#77: a download without a revision would follow `main`."""
    calls = []
    monkeypatch.delenv("LANG_ID_MODEL_PATH", raising=False)
    monkeypatch.setattr(identifier, "hf_hub_download", lambda **kw: calls.append(kw) or "dummy-model.bin")
    monkeypatch.setattr(identifier.fasttext, "load_model", lambda *a, **k: MagicMock())
    LanguageIdentifier()
    assert calls == [
        {"repo_id": identifier.LANG_ID_REPO, "filename": "model.bin", "revision": identifier.LANG_ID_REVISION}
    ]
    assert len(identifier.LANG_ID_REVISION) == 40


def test_a_configured_model_path_is_loaded_without_a_download(monkeypatch, tmp_path):
    model = tmp_path / "fasttext-lid.bin"
    model.write_bytes(b"weights")
    loaded = []
    monkeypatch.setenv("LANG_ID_MODEL_PATH", str(model))
    monkeypatch.setattr(identifier, "hf_hub_download", lambda **kw: pytest.fail("downloaded although a path is set"))
    monkeypatch.setattr(identifier.fasttext, "load_model", lambda path: loaded.append(path) or MagicMock())
    ident = LanguageIdentifier()
    assert loaded == [str(model)] and ident.load_error is None


def test_a_configured_path_that_is_not_a_file_starts_degraded(monkeypatch, tmp_path):
    monkeypatch.setenv("LANG_ID_MODEL_PATH", str(tmp_path / "missing.bin"))
    monkeypatch.setattr(identifier, "hf_hub_download", lambda **kw: pytest.fail("downloaded although a path is set"))
    ident = LanguageIdentifier()
    assert ident.model is None
    assert "LANG_ID_MODEL_PATH" in ident.load_error
