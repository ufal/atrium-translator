"""
processors/identifier.py – FastText language identification for ``--source_lang auto``.

:class:`LanguageIdentifier` wraps the FastText language-ID model
(``facebook/fasttext-language-identification``, the NLLB LID model: 218 ISO 639-3
labels). ``candidates()`` returns its top guesses as ISO 639-1 codes.

The pipeline does not use those guesses directly: it calls
:func:`processors.language.resolve_source_language`, which accepts a guess only when
it is long enough, confident enough, and a language the backend can translate, and
otherwise falls back to the element's own label, the document's language, or the
default source language. See that module for why.
"""

from __future__ import annotations

import contextlib
import io
import logging
import os

import fasttext
from huggingface_hub import hf_hub_download

from tool_limits import LANG_ID_SEGMENT_CHARS

from .language import DEFAULT_TOP_K, ISO3_TO_ISO1, normalise_for_detection

# (12-factor XI) Library module: getLogger only, never basicConfig. The root
# logger is configured in service/api.py's __main__ block. (issue #61)
logger = logging.getLogger(__name__)

#: The model and the Hub revision the translator loads (atrium-project#77): the same commit and
#: file atrium-ocr-postprocess bakes into its image. A download without a revision follows `main`,
#: so a release could start loading a different model the day the repository changed.
LANG_ID_REPO = "facebook/fasttext-language-identification"
LANG_ID_REVISION = "3af127d4124fc58b75666f3594bb5143b9757e78"
LANG_ID_FILENAME = "model.bin"


def lang_id_model_path() -> str:
    """The local model file: ``LANG_ID_MODEL_PATH`` (set in the published images), else the Hub.

    With the variable set, nothing is downloaded; a path that is not a file raises, and the
    identifier then starts degraded (see ``LanguageIdentifier.__init__``). Without it, the file
    is fetched once at the pinned revision into the Hugging Face cache (``HF_HOME``).
    """
    configured = os.getenv("LANG_ID_MODEL_PATH", "").strip()
    if configured:
        if not os.path.isfile(configured):
            raise FileNotFoundError(f"LANG_ID_MODEL_PATH={configured!r} is not a file")
        return configured
    return hf_hub_download(repo_id=LANG_ID_REPO, filename=LANG_ID_FILENAME, revision=LANG_ID_REVISION)


class LanguageIdentificationError(RuntimeError):
    """Detection was asked for and could not run: the model is not loaded, or it failed on a text.

    A failed step fails the job (D13, atrium-project#84): a segment whose language could not be
    detected is not translated from a fallback language as if it had been.
    """


class LanguageIdentifier:
    # ISO 639-3 (FastText / NLLB LID labels) → ISO 639-1. Unlisted codes pass
    # through as ISO 639-3, which no backend lists, so the resolver rejects them.
    # The table lives in processors/language.py (dependency-free, shared).
    CODE_MAP = ISO3_TO_ISO1

    def __init__(self):
        """
        Loads the FastText language-identification model: the file ``LANG_ID_MODEL_PATH``
        names (the published images carry it), or the pinned Hub revision.
        """
        # `load_error` is the declared half of a degraded start. Without it the
        # failure below was swallowed: self.model became None, detect() then
        # answered ("en", 0.0) for EVERY document, and nothing upstream could
        # tell that apart from a genuine English detection. In an egress-
        # restricted cluster hf_hub_download is exactly what fails, so the
        # service came up "healthy" and quietly mislabelled every source
        # language it was given. service/api.py's _deep_health() reads this.
        # The published images set LANG_ID_MODEL_PATH to the file they carry,
        # so they need no egress for it (atrium-project#77).
        self.load_error: str | None = None
        self._warned_unavailable = False
        try:
            model_path = lang_id_model_path()
            # fasttext 0.9.2's load_model() prints a notice to stderr on every load ("`load_model`
            # does not return WordVectorModel or SupervisedModel any more"), outside logging and
            # LOG_LEVEL; it says nothing about this model. Load errors still raise.
            with contextlib.redirect_stderr(io.StringIO()):
                self.model = fasttext.load_model(model_path)
        except Exception as e:
            self.load_error = f"{type(e).__name__}: {e}"
            logger.error(
                "Failed to load the FastText language-identification model (%s). "
                "Language detection is unavailable; a run or request with source_lang auto is refused "
                "until this is fixed (an explicit source_lang still works).",
                self.load_error,
            )
            self.model = None

    @classmethod
    def to_iso1(cls, label: str) -> str:
        """``__label__ces_Latn`` / ``ces_Latn`` / ``ces`` → ``cs``; unmapped codes pass through."""
        iso3 = label.replace("__label__", "").split("_")[0]
        return cls.CODE_MAP.get(iso3, iso3)

    def _warn_unavailable_once(self, default: str) -> None:
        # Once per process, not once per line: this path fires for every chunk
        # of every document, and a log line repeated thousands of times buries
        # the one at startup that says why.
        if not self._warned_unavailable:
            self._warned_unavailable = True
            logger.warning(
                "Language identification model is not loaded (%s); defaulting to %r.",
                self.load_error or "reason unrecorded",
                default,
            )

    def candidates(self, text, k: int = DEFAULT_TOP_K, max_chars: int | None = None) -> list[tuple[str, float]]:
        """FastText's top-*k* guesses for *text* as ``[(iso1_code, score), …]``, best first.

        The text is reduced to letters and single spaces first — digits and
        punctuation are most of an OCR fragment's characters and none of its
        language. Returns ``[]`` (never a made-up language) when the text has no
        letters; the resolver then falls back to hint / context / default.

        Raises :class:`LanguageIdentificationError` when the model is not loaded or
        the prediction fails (D13, atrium-project#84): detection was asked for, and a
        fallback language would pass for a detected one. Both entry points refuse
        ``source_lang=auto`` before translating when the model did not load.
        """
        if not self.model:
            raise LanguageIdentificationError(
                f"the language-identification model is not loaded ({self.load_error or 'reason unrecorded'})"
            )
        if max_chars is None:
            max_chars = LANG_ID_SEGMENT_CHARS.get()  # atrium-project#53
        clean = normalise_for_detection(text)[:max_chars]
        if not clean:
            return []
        try:
            labels, scores = self.model.predict(clean, k=k)
        except Exception as e:
            raise LanguageIdentificationError(f"language detection failed: {type(e).__name__}: {e}") from e
        return [(self.to_iso1(label), float(score)) for label, score in zip(labels, scores)]

    def detect(self, text):
        """
        Raw single best guess: ``(language_code, confidence_score)``.

        Kept for callers outside the pipeline. It is NOT what the pipeline uses:
        it returns any of FastText's 218 labels (unmapped ones as ISO 639-3) and
        answers ``("en", 0.0)`` when it cannot detect — use
        :func:`resolve_source_language` for a language that is safe to translate from.
        """
        if not self.model:
            self._warn_unavailable_once("en")
            return "en", 0.0

        if not text or not text.strip():
            return "en", 0.0

        # Lowercase for better detection
        clean_text = text.replace("\n", " ").lower()[: LANG_ID_SEGMENT_CHARS.get()]

        try:
            labels, scores = self.model.predict(clean_text)

            raw_label = labels[0].replace("__label__", "")
            iso3_code = raw_label.split("_")[0]
            lang_code = self.CODE_MAP.get(iso3_code, iso3_code)

            score = scores[0]
            return lang_code, score
        except Exception as e:
            logger.warning("Language detection prediction failed: %s: %s", type(e).__name__, e)
            return "en", 0.0
