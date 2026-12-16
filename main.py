"""
main.py – Entry point for the ATRIUM LINDAT Translation Wrapper.
"""

import argparse
import configparser
import csv
import logging
import os
import sys
from pathlib import Path

import requests

try:
    from tqdm import tqdm
except ImportError:

    def tqdm(iterable, *args, **kwargs):
        total = kwargs.get("total", len(iterable) if hasattr(iterable, "__len__") else None)
        desc = kwargs.get("desc", "Processing")
        for i, item in enumerate(iterable, 1):
            if total:
                sys.stdout.write(f"\r[INFO] {desc}: {i}/{total} ({i / total * 100:.1f}%)")
            else:
                sys.stdout.write(f"\r[INFO] {desc}: {i} items")
            sys.stdout.flush()
            yield item
        print()


from atrium_document import DocumentRecord, canonical_doc_id, load_document, validate_baseline
from atrium_limits import ContentLimitError, LimitExceeded
from atrium_paradata import ParadataLogger
from processors.backend import TranslationBackend, get_backend
from processors.identifier import LanguageIdentifier
from processors.language import (
    SourceLanguagePolicy,
    allowed_source_languages,
    language_pair_problem,
    normalise_lang_code,
)
from processors.limit_notes import collecting
from tool_limits import TRANSLATION_CHUNK_CHARS
from utils import (
    DEFAULT_OUTPUT_MODE,
    OUTPUT_MODES,
    XML_KIND_ALTO,
    invalid_xpaths,
    load_xsd,
    normalize_output_mode,
    process_alto_xml,
    process_metadata_xml,
    validate_xml_with_xsd,
    xml_kind,
)

# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────


def translated_filename(input_name, target_lang: str) -> str:
    """The translated file's name: ``<doc>_<target>.alto.xml`` for an ALTO name, else
    ``<stem>_<target><suffix>``. The command line and ``/translate`` name their output with this
    one function (atrium-project#72); the service used to carry its own copy."""
    name = Path(str(input_name)).name
    if name.endswith(".alto.xml"):
        return f"{name[: -len('.alto.xml')]}_{target_lang}.alto.xml"
    path = Path(name)
    return f"{path.stem}_{target_lang}{path.suffix}"


def build_run_config(
    *,
    backend_name: str,
    source_lang: str,
    target_lang: str,
    mode: str,
    output_mode: str,
    translator=None,
    default_source_lang: str | None = None,
    allowed_languages=None,
    formats: str = "",
    xsd: str = "",
    xsd_strict: bool = False,
    fast_align: bool = False,
) -> dict:
    """The run's parameters as its paradata records them: one builder for the command line and
    the service (atrium-project#72), so a batch run and a ``/translate`` call record the same keys.

    Settings only (atrium-project#84 decision 1): never a path or the name of a file the run read
    or wrote. The records are the run's inputs and outputs by distribution name; the vocabulary, a
    local XSD and the command line's field list are parameters by file name and SHA-512
    (`run_file_parameters`, atrium-project#84 Q23). An XSD given as a URL is a setting (``xsd_url``).

    *mode* is ``alto``, ``metadata`` or, when each file's root element decides, ``detect``.
    *translator* is the live backend when there is one: its ``base_url`` (LINDAT) or
    ``describe()`` (CT2, LLM) names what the run actually called. Without it the backend's
    settings are resolved the way the backend resolves them.
    """
    backend_name = str(backend_name or "lindat")
    cfg = {
        "source_lang": str(source_lang),
        "target_lang": str(target_lang),
        "formats": str(formats or ""),
        "mode": str(mode),
        # #46: replace vs append is an output-CONTRACT choice, so it belongs in the
        # provenance record — a consumer holding the artifact needs to know whether
        # the source-language text was kept beside the translation or overwritten.
        "output_mode": str(output_mode or DEFAULT_OUTPUT_MODE),
        "translation_backend": backend_name,
        "xsd_url": str(xsd) if "://" in str(xsd or "") else "",
        "xsd_strict": bool(xsd_strict),
        "fast_align": bool(fast_align),
        "chunk_limit": TRANSLATION_CHUNK_CHARS.get(),
        "lang_id_model": "facebook/fasttext-language-identification",
    }

    # The endpoint or model the run actually calls (atrium-project#63, finding M1). A LINDAT run
    # records the host its backend resolves; any other backend records what describe() reports
    # and never a LINDAT endpoint it did not contact. Imported here: the translator modules pull
    # requests and the backends' own dependencies, which a run on another backend does not need.
    if backend_name == "lindat":
        url = getattr(translator, "base_url", None) if translator is not None else None
        if not isinstance(url, str) or not url.strip():
            from processors.translator import resolve_translation_url

            url = resolve_translation_url()
        cfg["translation_api"] = url.rstrip("/") + "/"
    else:
        describe = getattr(translator, "describe", None) if translator is not None else None
        if not callable(describe) and backend_name == "ct2":
            from processors.ct2_translator import CT2Translator

            describe = CT2Translator().describe
        elif not callable(describe) and backend_name == "openai_compatible":
            from processors.llm_translator import LLMTranslator

            describe = LLMTranslator().describe
        details = describe() if callable(describe) else None
        if isinstance(details, dict):
            cfg.update(details)

    # The language-identification policy actually in force (processors/language.py).
    # Meaningful only with source_lang=auto; recorded either way so two runs can be compared.
    # Without the backend's language set (the command line builds this before the backend
    # exists) the set is reported as the backend's; main() records the set itself once the
    # backend is up, so both entry points name the same languages.
    cfg.update(SourceLanguagePolicy.from_env(default=default_source_lang, allowed=allowed_languages).describe())
    if cfg["lang_id_languages"] == "any" and allowed_languages is None:
        cfg["lang_id_languages"] = "backend-supported"
    return cfg


def run_outcome_config(
    *,
    protected_by_doc: dict | None = None,
    degenerate_by_doc: dict | None = None,
    xsd_verdicts: dict | None = None,
    xsd_strict: bool = False,
) -> dict:
    """What a run adds to its paradata config once its documents are translated: one helper for
    the command line and the service (atrium-project#72), so a batch run and a ``/translate`` call
    record the same keys.

    *protected_by_doc* (``{doc_id: terms}``, with a vocabulary) and *degenerate_by_doc*
    (``{doc_id: replies}``, LINDAT) give ``vocabulary_protected_terms`` and
    ``lindat_degenerate_replies`` with their ``_total``; *xsd_verdicts* (``{file: (doc_id, valid)}``,
    with a schema) gives ``xsd_validation``. A key is left out when its input is empty.
    """
    cfg: dict = {}
    if protected_by_doc:
        cfg["vocabulary_protected_terms"] = dict(protected_by_doc)
        cfg["vocabulary_protected_terms_total"] = sum(protected_by_doc.values())
    if degenerate_by_doc:
        cfg["lindat_degenerate_replies"] = dict(degenerate_by_doc)
        cfg["lindat_degenerate_replies_total"] = sum(degenerate_by_doc.values())
    if xsd_verdicts:
        invalid = sorted(doc for doc, ok in xsd_verdicts.values() if not ok)
        cfg["xsd_validation"] = {
            "valid": len(xsd_verdicts) - len(invalid),
            "invalid": invalid,
            "strict": bool(xsd_strict),
        }
    return cfg


def degenerate_replies(translator) -> int | None:
    """The degenerate replies the backend re-requested for the last document (LINDAT), or None
    for a backend that does not count them."""
    count = getattr(translator, "degenerate_replies", None)
    return count if isinstance(count, int) and not isinstance(count, bool) else None


def _build_paradata_config(args, config: configparser.ConfigParser, translator=None, allowed_languages=None) -> dict:
    """The command line's run parameters, through the builder the service uses (``build_run_config``):
    settings only; the files it reads are parameters by name and SHA-512 (``run_file_parameters``). With the live
    *translator*, what its backend reports (``describe()``, the LINDAT host) and the languages it
    accepts, as the service records them once its backend is warm."""
    return build_run_config(
        translator=translator,
        allowed_languages=allowed_languages,
        backend_name=str(getattr(args, "backend", "") or "lindat"),
        source_lang=args.source_lang,
        target_lang=args.target_lang,
        mode=_run_mode(args),
        output_mode=str(getattr(args, "output_mode", DEFAULT_OUTPUT_MODE) or DEFAULT_OUTPUT_MODE),
        default_source_lang=getattr(args, "default_source_lang", None),
        formats=str(args.formats),
        xsd=str(args.xsd or ""),
        xsd_strict=bool(getattr(args, "xsd_strict", False)),
        fast_align=bool(getattr(args, "fast_align", False)),
    )


def run_file_parameters(*, vocabulary=None, xsd=None, xpaths=None) -> dict:
    """The files a run reads besides the record, as the parameters they are (atrium-project#84 Q23):
    ``vocabulary``, ``xsd`` (a local one; an XSD URL is the setting ``xsd_url``) and the command
    line's field list ``xpaths_file``, each ``{"name": <file name>, "sha512": …}``. They shaped the
    translation but are no distribution, so they are not the action's `object`: in AMČR's
    `paradata/metadata-en` the object is `metadata` alone. Those not given, or not files, are left out."""
    from atrium_paradata import name_only, sha512_of

    files = {"vocabulary": vocabulary, "xsd": None if "://" in str(xsd or "") else xsd, "xpaths_file": xpaths}
    return {
        key: {"name": name_only(str(path)), "sha512": sha512_of(path=str(path))}
        for key, path in files.items()
        if path and Path(str(path)).is_file()
    }


def _run_mode(args) -> str:
    """``alto`` or ``metadata`` when the caller chose (``--alto``, ``--xpaths``, ``--formats``),
    ``detect`` when each file's root element decides (``utils.xml_kind``)."""
    if getattr(args, "mode_explicit", True):
        return "alto" if args.alto else "metadata"
    return "detect"


#: (atrium-project#10, D4) One-shot latch for the "validation is unavailable" warning.
#: The gate below runs once per input file and a batch run walks a whole directory, so
#: repeating the line per document would bury every other diagnostic of the run. Loud
#: once is the point; loud once per file is noise that gets filtered.
_VALIDATION_UNAVAILABLE_WARNED = False


def _doc_warn(message: str) -> None:
    """stderr, in atrium_document's own ``[document]`` voice.

    These lines interleave with the shared module's unconditional stderr diagnostics
    ("baseline … not found", "contributed no block"), and the accretion trace of a run is
    only readable if all of it lands in one stream with one prefix — hence stderr and the
    ``[document]`` tag rather than this file's usual ``[WARN]`` on stdout.
    """
    print(f"[document] WARNING – {message}", file=sys.stderr)


def _warn_validation_unavailable(reason: str) -> None:
    """(D4) The gate could not run at all. Announced ONCE, loudly, never silently.

    ``validate_document()`` deliberately raises rather than passing when ``jsonschema`` is
    absent, because a gate that quietly becomes a no-op is indistinguishable from a passing
    one. Degrading loudly preserves that property while honouring rule 3 — a missing optional
    dependency must not stop a standalone run from producing its output.
    """
    global _VALIDATION_UNAVAILABLE_WARNED
    if _VALIDATION_UNAVAILABLE_WARNED:
        return
    _VALIDATION_UNAVAILABLE_WARNED = True
    _doc_warn(
        f"schema validation is DISABLED for this run — {reason}. This is a DEGRADED gate, "
        f"not a pass: records are being written unchecked. Install the missing dependency "
        f"(requirements.txt declares jsonschema for exactly this call)."
    )


def _baseline_is_invalid(baseline: Path | None) -> bool:
    """Validate the INHERITED baseline before the translator accretes onto it (D4).

    Warns and returns True on a schema failure rather than refusing to run: the defect
    belongs to whichever upstream tool wrote it, and turning one bad record into a stalled
    pipeline is worse than passing it through (rule 6 already commits to carrying unknown
    content forward). The flag downgrades the own-output gate below from raise to warn, so
    this stage is not blamed for a defect it inherited.

    A baseline that cannot be READ at all is not this function's problem —
    ``DocumentRecord.open()`` reports on it a few lines later, with the right message.

    An AMČR seed (``doc_id`` and ``source`` only, atrium-project#71) is checked against the seed
    profile (``validate_baseline``), not the full schema it could never pass: it used to be
    reported here as an invalid baseline, which also demoted this stage's own output gate.
    """
    if not baseline or not Path(baseline).exists():
        return False
    try:
        record = load_document(str(baseline))
    except Exception:
        return False
    try:
        validate_baseline(record)
    except (RuntimeError, FileNotFoundError) as exc:
        # RuntimeError = jsonschema missing; FileNotFoundError = the schema itself was not
        # vendored next to the module. Neither means "the record is bad".
        _warn_validation_unavailable(str(exc))
        return False
    except Exception as exc:
        _doc_warn(
            f"inherited baseline {Path(baseline).name} does not validate against "
            f"atrium_document.schema.json — {exc}. It is handed back anyway, with nothing "
            f"added (the translator writes no block)."
        )
        return True
    return False


def record_doc_id(file_path: Path, baseline: Path | None) -> str:
    """The doc_id the RECORD is keyed on — inherited from the baseline, not guessed (D1/D3).

    The translator is the one stage whose input is never the original document. ALTO
    postprocess splits pages out as ``PAGE_ALTO/<doc>/<doc>-1.alto.xml`` and that is what the
    pipeline hands us, so ``canonical_doc_id()`` — which strips pipeline SUFFIXES and knows
    nothing about page labels — correctly answers ``<doc>-1``. Correct for the file; wrong for
    the record, and the E2E gate is where that showed up (hub run 31076188660): stage 3 wrote
    ``CTX000000003-1`` into a chain whose other four stages all said ``CTX000000003``. Every
    upstream block was still carried through, but under a key nothing downstream would ever
    look up again — an orphan, which is exactly what `assert_doc_id_stable()` exists to catch.

    Stripping a trailing ``-<n>`` here would be the wrong repair: ``sbn.2019-1`` is a legal
    document name, so no filename rule can tell a page label from the document's own last
    segment. The baseline does not have to guess — the originator already wrote the answer
    into it. So: inherit when there is a baseline, fall back to `canonical_doc_id()` on the
    filename when there is not (rule 3, a standalone run has no document context to inherit).

    ``DocumentRecord`` applies the same rule to the record it writes, so this function is not
    what keeps the id honest — it is what keeps the CSV log's `file` column and the paradata
    key, both computed OUTSIDE the record, agreeing with what lands inside it.

    An unreadable or id-less baseline falls back to the filename rather than raising:
    ``DocumentRecord.open()`` reports that case a few lines later, with the right message.
    """
    derived = canonical_doc_id(file_path)
    if not baseline or not Path(baseline).exists():
        return derived
    try:
        inherited = canonical_doc_id(load_document(str(baseline)))
    except Exception:
        return derived
    return inherited or derived


#: The namespace of an OAI-PMH response (AMČR's `GetRecord` answers in it).
OAI_PMH_NS = "http://www.openarchives.org/OAI/2.0/"


def _oai_pmh_error(content: bytes) -> str | None:
    """The `<error>` of an OAI-PMH response, as "code: message", or None.

    An OAI-PMH repository answers an unknown record id (`idDoesNotExist`) with HTTP 200 and an
    `<error>` element, so `raise_for_status()` lets it through; it used to be saved and
    "translated" as if it were the record (D13, atrium-project#84)."""
    from lxml import etree  # noqa: PLC0415  (the translator's XML stack)

    try:
        root = etree.fromstring(content, parser=etree.XMLParser(resolve_entities=False, no_network=True))
    except etree.XMLSyntaxError:
        return None
    if root.tag != f"{{{OAI_PMH_NS}}}OAI-PMH":
        return None
    error = root.find(f"{{{OAI_PMH_NS}}}error")
    if error is None:
        return None
    return f"{error.get('code') or 'error'}: {(error.text or '').strip()}"


def fetch_xml_from_url(url: str, download_dir: Path) -> Path | None:
    """
    Download a single XML URL to *download_dir* and return the local path. A download that
    fails, or an OAI-PMH answer that is an `<error>` (e.g. `idDoesNotExist`), returns None: the
    caller counts it as a failed file.
    """
    try:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        response.raise_for_status()
        oai_error = _oai_pmh_error(response.content)
        if oai_error:
            raise ValueError(f"the repository answered with an OAI-PMH error ({oai_error})")

        raw_id = url.split("=")[-1].replace("https://api.aiscr.cz/id/", "")
        safe_name = "".join(c for c in raw_id if c.isalpha() or c.isdigit() or c in ("-", "_")).rstrip()
        local_path = download_dir / f"{safe_name}.xml"

        local_path.write_bytes(response.content)
        return local_path

    except Exception as e:
        print(f"[ERROR] Failed to download {url}: {e}")
        return None


def _read_config(config_path: Path) -> configparser.ConfigParser:
    """
    Parse *config_path* with configparser.
    """
    cfg = configparser.ConfigParser()
    if not config_path.exists():
        return cfg

    content = config_path.read_text(encoding="utf-8")
    has_header = any(
        line.strip().startswith("[")
        for line in content.splitlines()
        if line.strip() and not line.strip().startswith("#")
    )
    if not has_header:
        content = "[DEFAULT]\n" + content

    cfg.read_string(content)
    return cfg


def parse_arguments():
    """
    Parse CLI arguments and merge with config-file defaults.
    """
    parser = argparse.ArgumentParser(description="ATRIUM – LINDAT Translation Wrapper (XML-focused)")
    parser.add_argument("input_path", type=Path, nargs="?", default=None)
    parser.add_argument("--output", "-o", type=Path, default=None)
    parser.add_argument(
        "--source_lang",
        "-src",
        type=str,
        default=None,
        help="Source language code (e.g. cs, fr) or 'auto' for detection. Default: value from config.txt, or 'cs'.",
    )
    parser.add_argument(
        "--default-source-lang",
        type=str,
        default=None,
        help="With --source_lang auto: the language used when detection cannot be trusted — "
        "text too short, low confidence, or a language the backend cannot translate — and "
        "neither the element's own label nor the document's language settles it. "
        "Precedence: this flag, then config.txt's 'default_source_lang', then the "
        "DEFAULT_SOURCE_LANG env var, then 'cs'.",
    )
    parser.add_argument(
        "--target_lang",
        "-tgt",
        type=str,
        default=None,
        help="Target language code (e.g. en). Default: 'en'.",
    )
    parser.add_argument(
        "--formats",
        type=str,
        default=None,
        help="Comma-separated list of file extensions to process (e.g. alto.xml,txt).",
    )
    parser.add_argument("--config", "-c", type=Path, default=Path("config.txt"))
    parser.add_argument("--alto", action="store_true", help="Enable ALTO XML in-place translation mode.")
    parser.add_argument("--xpaths", type=Path, default=None, help="Path to a file listing AMCR XPath targets.")
    parser.add_argument("--xsd", type=str, default=None, help="URL or path to XSD schema for output validation.")
    parser.add_argument(
        "--xsd-strict",
        action="store_true",
        default=None,
        help="With --xsd: a translated record that fails validation counts as a failed document "
        "(exit 3; the XML is still written). Default: env XSD_STRICT, else off (a WARNING only).",
    )
    parser.add_argument(
        "--vocabulary",
        type=Path,
        default=None,
        help="Path to a CSV vocabulary file (source_lemma,target_translation).",
    )
    parser.add_argument(
        "--document-json",
        type=Path,
        default=None,
        help="Optional baseline ATRIUM Document JSON to append to (accretion model).",
    )
    parser.add_argument(
        "--document-json-out",
        type=Path,
        default=None,
        help="Destination path for the updated ATRIUM Document JSON.",
    )
    parser.add_argument(
        "--download-dir",
        type=Path,
        default=None,
        help="Directory for URL-ingested inputs (default: <output>/downloaded_inputs).",
    )
    parser.add_argument(
        "--output-mode",
        type=str,
        choices=list(OUTPUT_MODES),
        default=None,
        help=(
            "How the translation is written into the document (issue #46). "
            "'replace' (default) overwrites the source-language field. "
            "'append' keeps it and adds an xml:lang-marked sibling beside it, "
            "following AMCR's own heslo/heslo_en convention. For ALTO, append keeps "
            "every String's CONTENT and adds the translation as "
            '<ALTERNATIVE PURPOSE="translation:<lang>">. Precedence: this flag, then '
            "config.txt's 'output_mode', then the OUTPUT_MODE env var, then 'replace'."
        ),
    )
    parser.add_argument(
        "--fast-align",
        action="store_true",
        help="ALTO only: distribute block tokens by source word count instead of "
        "translating each line as an anchor. Far fewer API calls; slightly "
        "coarser line splits.",
    )
    parser.add_argument(
        "--backend",
        type=str,
        default=None,
        help="Translation backend to use: 'lindat' (default, LINDAT CUBBITT), "
        "'openai_compatible' (an OpenAI-compatible LLM API, configured via the LLM_* "
        "env vars) or 'ct2' (a CTranslate2 model run locally, needs "
        "requirements-ct2.txt and the CT2_* env vars). Default: config "
        "'translation_backend', then env TRANSLATION_BACKEND, then 'lindat'. "
        "See docs/translation-backends.md.",
    )

    args = parser.parse_args()
    config = _read_config(args.config)
    defaults = config["DEFAULT"] if "DEFAULT" in config else {}
    # Asked for on the command line, before config.txt fills the gaps (see `formats` below).
    xpaths_on_cli = args.xpaths is not None
    # The mode is the caller's when the command line names it: --alto, --xpaths or --formats.
    # Otherwise each file's root element decides (utils.xml_kind), as /translate decides an
    # upload sent without is_alto (atrium-project#72); config.txt's `formats` then only says
    # which files a directory scan picks up.
    args.mode_explicit = bool(args.alto or xpaths_on_cli or args.formats is not None)

    if args.input_path is None and "input_path" in defaults:
        args.input_path = Path(defaults["input_path"])
    if args.output is None and "output" in defaults:
        args.output = Path(defaults["output"])
    if args.source_lang is None:
        args.source_lang = defaults.get("source_lang", "cs")
    if getattr(args, "default_source_lang", None) is None:
        # Same precedence chain as --output-mode: CLI, config.txt, environment, default.
        args.default_source_lang = (
            defaults.get("default_source_lang") or os.environ.get("DEFAULT_SOURCE_LANG") or "cs"
        ).strip()
    if args.target_lang is None:
        args.target_lang = defaults.get("target_lang", "en")
    # "CS", "cs-CZ" and "ces" name the same language as "cs": one code from here on, so the
    # pair check, the file names and the record agree (translator#4).
    if str(args.source_lang).strip().lower() != "auto":
        args.source_lang = normalise_lang_code(args.source_lang) or args.source_lang
    args.target_lang = normalise_lang_code(args.target_lang) or args.target_lang
    if args.formats is None:
        args.formats = defaults.get("formats", "xml")
        # The shipped config.txt says `formats = alto.xml` (the ALTO sample), which turns
        # ALTO mode on below. A command line that names --xpaths asks for a metadata run:
        # left alone, it would scan for *.alto.xml, find none and exit 2, or translate only
        # the ALTO file of a mixed directory (issue #46). --formats / --alto still decide.
        if xpaths_on_cli and not args.alto and "alto.xml" in args.formats.lower():
            print(
                f"[INFO] --xpaths given: metadata mode with formats 'xml,txt' "
                f"(config.txt formats = {args.formats!r} is the ALTO setting; pass --formats to choose)."
            )
            args.formats = "xml,txt"
    if args.backend is None:
        args.backend = defaults.get("translation_backend") or os.environ.get("TRANSLATION_BACKEND") or "lindat"
    # The field list comes with each job (D34): AMČR's list (aiscr-webamcr#3570) is passed per
    # run with --xpaths. There is no default; amcr-fields.example.txt is a template example only.
    if args.xsd_strict is None:
        args.xsd_strict = os.environ.get("XSD_STRICT", "").strip().lower() in ("1", "true", "yes", "on")
    if args.output_mode is None:
        # Same precedence chain as --backend: CLI wins, then config.txt, then the
        # environment, then the shipped default. OUTPUT_MODE is read here as well
        # as in the service so a containerised BATCH run can set the mode without
        # rewriting config.txt (12-factor III).
        args.output_mode = normalize_output_mode(
            defaults.get("output_mode") or os.environ.get("OUTPUT_MODE") or DEFAULT_OUTPUT_MODE,
            source="output_mode",
        )

    if args.vocabulary is None and "vocabulary" in defaults:
        vocab_candidate = Path(defaults["vocabulary"])
        if vocab_candidate.exists():
            args.vocabulary = vocab_candidate

    if not args.alto and args.formats and "alto.xml" in args.formats.lower():
        args.alto = True

    return args, config


def generate_output_path(input_file: Path, base_output: Path, args, is_batch: bool = False) -> Path:
    """Build the destination path for a translated XML file."""
    new_filename = translated_filename(input_file.name, args.target_lang)

    if is_batch:
        return base_output / new_filename
    if base_output:
        if base_output.is_dir():
            return base_output / new_filename
        return base_output
    return input_file.with_name(new_filename)


#: The AMČR distribution names this tool's paradata use (paradata 3.0, atrium-project#84): the
#: record-level job reads `metadata` and writes `metadata-en`; full-text and ALTO translation
#: read the document's original (a name AMČR has not settled yet, atrium-project#84 Q11).
METADATA_DISTRIBUTION = "metadata"
METADATA_EN_DISTRIBUTION = "metadata-en"
ORIGINAL_DISTRIBUTION = "original"


def _record_translation_facts(paradata_logger, doc_id: str, facts: dict) -> None:
    """Add one document's translation facts (the language pair, the backend, the output mode,
    the language detected, the unsupported languages met) to the run's `translations` parameter,
    keyed by doc_id. Language codes and counts only: no field text (D34)."""
    if not facts:
        return
    current = dict((getattr(paradata_logger, "_parameters", {}) or {}).get("translations") or {})
    current[str(doc_id)] = dict(facts)
    paradata_logger.set_parameter("translations", current)


def log_backend_components(translator, paradata_logger, *, detected: bool = False) -> None:
    """Record the components this run's translation uses, on *paradata_logger*.

    FastText when the source language was detected (*detected*), then the selected
    backend's own set: ``license_components(vocab_loaded)`` where the backend has
    one (issue #4), else the historical LINDAT set. ``log_component`` is a dict
    write, so calling this again is a no-op. Each component is listed with its own
    terms (paradata 3.0, atrium-project#84); no licence is computed from the list.
    """
    if detected:
        paradata_logger.log_component("fasttext")
    vocab_loaded = bool(getattr(translator, "vocabulary", None))
    components_fn = getattr(translator, "license_components", None)
    if callable(components_fn):
        for comp in components_fn(vocab_loaded):
            paradata_logger.log_component(comp)
        return
    paradata_logger.log_component("lindat_cubbitt")
    if vocab_loaded:
        for comp in ("udpipe2_engine", "udpipe2_models", "amcr_vocab", "teater_data"):
            paradata_logger.log_component(comp)


def _refused(logger: ParadataLogger) -> int:
    """A usage error found once the run has started: nothing was translated. The run's paradata
    say `failed` (D13, atrium-project#84), not `completed` with nothing in them."""
    logger.fail("usage error: the run was refused before anything was translated")
    return EXIT_USAGE


def process_single_file(
    file_path: Path,
    output_file: Path,
    args: argparse.Namespace,
    translator: TranslationBackend,
    identifier: LanguageIdentifier | None,
    xpaths_list: list[str],
    _logger: ParadataLogger,
    xsd_schema=None,
    lang_policy: SourceLanguagePolicy | None = None,
    xsd_verdicts: dict | None = None,
    name_log: bool = False,
    xsd_errors: dict | None = None,
) -> tuple[bool, int]:
    """
    Process a single XML file (ALTO or metadata).
    Returns a tuple: (success: bool, protected_count: int)

    *xsd_schema* is a precompiled ``etree.XMLSchema`` (or ``None``).
    It is compiled once in ``main()`` via ``load_xsd`` rather than
    per-file to avoid redundant network round-trips (M2). With a schema, the
    verdict of a metadata record is stored in *xsd_verdicts* (when given) as
    ``{file name: (doc_id, valid)}``, for the run's summary and paradata.

    *lang_policy* is the source-language policy for ``--source_lang auto``
    (built once in ``main()``); ``None`` lets ``utils`` build it from the
    environment and the backend.

    *xsd_errors* (when given) receives ``{file name: the validator's messages}`` for a record that
    fails a strict XSD check: the translation itself is not kept (D13), so the service reads its 422
    detail from here.

    *name_log*: the command line names the ``_log.csv`` it wrote as an output entry, by file name
    and SHA-512 (atrium-project#84 decision 1). The service does not: its record is
    ``paradata/metadata-en``, which holds no per-field log.
    """
    translator.reset_protected_count()
    # LindatTranslator also counts replies it rejected as degenerate and re-requested;
    # other backends have no such counter, so this is duck-typed.
    reset_degenerate = getattr(translator, "reset_degenerate_count", None)
    if callable(reset_degenerate):
        reset_degenerate()

    # D3 (atrium-project#10): one derivation for the whole run, through the shared module.
    # The old `file_path.name.split(".")[0]` agreed with canonical_doc_id() only by luck of
    # the sample naming convention — a doc_id with an embedded dot (`CTX01.v2.alto.xml`)
    # truncated to `CTX01` here while every other tool kept `CTX01.v2`, forking this repo's
    # record away from the rest of the pipeline for the same physical document.
    #
    # `file_key` names what THIS INVOCATION READ; `doc_id` names the DOCUMENT the record is
    # keyed on, and the two are not the same thing whenever the input is a page split out of
    # a multi-page original — which, in the ecosystem pipeline, is always (see
    # record_doc_id). The CSV log keeps the per-FILE name because it holds per-line rows and
    # a document-level name would make page 2 of a batch truncate page 1's log. The record
    # takes `doc_id` everywhere: in its key, in its default filename (rule 1's
    # `<doc_id>.document.json`, and what DocumentRecord.finalize() would pick on its own), in
    # the log's `file` column, and in the paradata key — a record whose NAME disagreed with
    # the id INSIDE it is the same class of defect as the fork this derivation now avoids.
    file_key = canonical_doc_id(file_path)
    doc_id = record_doc_id(file_path, args.document_json)
    csv_log_path = output_file.with_name(f"{file_key}_log.csv")
    doc_json_out = args.document_json_out or output_file.with_name(f"{doc_id}.document.json")
    success = False

    # The log is written to a sibling `.partial` file and swapped in only once the
    # translated XML has been written. Opening the real `_log.csv` with "w" at the
    # START (as this used to) truncated the previous log for the whole run — 10-20
    # minutes on the ALTO sample, since utils.py emits the rows only when the
    # document is finished (they come out in document order after the end-of-
    # document re-run) — so a snapshot taken mid-run, or a run that was killed, left
    # an EMPTY log next to the previous run's XML. os.replace() is atomic on the same
    # filesystem: a reader sees the old complete log or the new one, never neither.
    partial_log_path = csv_log_path.with_name(csv_log_path.name + ".partial")
    xml_written = False

    # Every limit that shapes this file's translation without refusing it (a sampled
    # language window, a split segment, a segment left in the source language) is recorded
    # here and lands in the paradata's `limits_applied` — and, from the service, in the
    # response (atrium-project#53). See processors/limit_notes.py for why one collector per
    # call is sound.
    with collecting() as limit_notes, open(partial_log_path, "w", encoding="utf-8", newline="") as csv_file:
        csv_writer = csv.writer(csv_file, lineterminator="\n")
        # `status` (last column): ok | rerun | approx_alignment | untranslated | unsupported_lang — how the
        # line's translation was obtained, so a reviewer can go straight to the lines
        # that were flagged during processing (see utils.STATUS_*).
        csv_writer.writerow(
            [
                "file",
                "page_num",
                "line_num",
                f"text_{args.source_lang}",
                f"text_{args.target_lang}",
                "status",
            ]
        )

        try:
            # Record schema 2.0 (atrium-project#84): the translator writes nothing into the
            # record. A record given with the file is read for its doc_id and handed back
            # unchanged; an invalid one is only reported.
            _baseline_is_invalid(args.document_json)
            # Opened before translating, so a record that cannot be read fails the file first.
            sent = (
                DocumentRecord.open(doc_id, "translator", baseline=args.document_json)
                if args.document_json and Path(args.document_json).is_file()
                else None
            )
            facts: dict = {}
            if args.alto:
                process_alto_xml(
                    file_path,
                    output_file,
                    translator,
                    args.source_lang,
                    args.target_lang,
                    csv_writer,
                    identifier,
                    line_anchors=not args.fast_align,
                    facts=facts,
                    backend=args.backend,
                    doc_id=doc_id,
                    output_mode=getattr(args, "output_mode", DEFAULT_OUTPUT_MODE),
                    lang_policy=lang_policy,
                )
                xml_written = True
                # Full-text and ALTO translation is not a pipeline step: nothing it writes is a
                # stored distribution, so the paradata name only what it read.
                _logger.add_input(ORIGINAL_DISTRIBUTION, path=str(file_path), media_type="application/xml")
            else:
                xsd_valid = process_metadata_xml(
                    file_path,
                    output_file,
                    xpaths_list,
                    translator,
                    args.source_lang,
                    args.target_lang,
                    xsd_schema=xsd_schema,
                    csv_writer=csv_writer,
                    identifier=identifier,
                    facts=facts,
                    backend=args.backend,
                    doc_id=doc_id,
                    output_mode=getattr(args, "output_mode", DEFAULT_OUTPUT_MODE),
                    lang_policy=lang_policy,
                )
                if xsd_verdicts is not None and xsd_valid is not None:
                    xsd_verdicts[file_path.name] = (doc_id, bool(xsd_valid))
                if xsd_valid is False and getattr(args, "xsd_strict", False):
                    # D13, the same on the command line and in the service: a translation that
                    # does not validate under --xsd-strict is not a result. Nothing is written or
                    # named as an output, and the document fails (the service answers 422).
                    if xsd_errors is not None:
                        xsd_errors[file_path.name] = xsd_error_text(Path(output_file), xsd_schema)
                    Path(output_file).unlink(missing_ok=True)
                    raise XsdStrictError(f"{file_path.name}: the translation does not validate (--xsd-strict)")
                xml_written = True
                # The record-level job (contract §6): `metadata` in, `metadata-en` out, each by
                # SHA-512. The field list is a parameter; no field text enters the paradata.
                _logger.add_input(METADATA_DISTRIBUTION, path=str(file_path), media_type="application/xml")
                _logger.add_output(METADATA_EN_DISTRIBUTION, path=str(output_file), media_type="application/xml")

            # What shaped this document's translation (the language pair, the backend, the
            # output mode, the language detected): parameters of the run, per document.
            _record_translation_facts(_logger, doc_id, facts)

            # The components this translation used (see log_backend_components).
            log_backend_components(translator, _logger, detected=identifier is not None)

            # A record sent with the file goes back with nothing added: the translator owns no
            # block (`translations` and `entities[].translation_en` are reserved, not in the
            # pilot). It is handed on as a 2.0 record — a seed gains `schema_version` and
            # `record_type`, a 1.x record is migrated — and its content is unchanged.
            if sent is not None:
                sent.finalize(str(doc_json_out))
                _logger.log_success("json")

            _logger.log_success("xml")
            _logger.log_success("csv")
            success = True

        except (LimitExceeded, ContentLimitError):
            # A limit refusal is the caller's answer (413/422/504 `limit_exceeded`), not a
            # per-file failure to log and skip (atrium-project#53). A limit that trimmed,
            # skipped or stopped content fails the job (D13): nothing of it is a result.
            _logger.note_limits(limit_notes)
            raise
        except Exception as e:
            print(f"[ERROR] Failed processing '{file_path.name}': {e}")
            _logger.log_skip(str(file_path), str(e))

        _logger.note_limits(limit_notes)

    # The log describes the translated XML, so it is published whenever that XML was
    # (re)written — even if a later step such as the document-record gate failed. If
    # translation itself failed, an existing log stays beside the previous XML it
    # describes; with no previous log, the (header-only) log is still published, so a
    # failed document is visible in the output folder as before.
    if xml_written or not csv_log_path.exists():
        os.replace(partial_log_path, csv_log_path)
        # A file the command line wrote that is not a distribution: named by its file name and
        # SHA-512, `stored: false` (atrium-project#84 decision 1); its rows stay out of the paradata.
        if name_log:
            _logger.add_output_files(str(csv_log_path), media_type="text/csv")
    else:
        partial_log_path.unlink(missing_ok=True)

    protected = translator.protected_count if translator.vocabulary else 0
    return success, protected


# ──────────────────────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────────────────────


def _file_args(args, file_path: Path, is_batch: bool) -> argparse.Namespace:
    """The run's arguments for one file: in a batch, its own baseline and record path.

    ``--document-json`` and ``--document-json-out`` are directories in a batch (checked in
    ``main``): the baseline is ``<dir>/<doc_id>.document.json`` when it exists, and the record
    is written to ``<out dir>/<doc_id>.document.json``. A one-file run keeps them as given.
    """
    file_args = argparse.Namespace(**vars(args))
    if not is_batch:
        return file_args
    baseline = None
    if args.document_json:
        candidate = Path(args.document_json) / f"{canonical_doc_id(file_path)}.document.json"
        baseline = candidate if candidate.is_file() else None
    file_args.document_json = baseline
    if args.document_json_out:
        out_dir = Path(args.document_json_out)
        out_dir.mkdir(parents=True, exist_ok=True)
        file_args.document_json_out = out_dir / f"{record_doc_id(file_path, baseline)}.document.json"
    return file_args


def _read_xpaths(path: Path) -> list[str]:
    """The XPaths of a ``--xpaths`` file: one per line, blank lines and comments left out. A line is
    a comment when it starts with ``#`` after its leading spaces, as in the service's ``xpaths``
    field (``service/api.py`` ``_parse_xpaths``)."""
    with open(path, "r", encoding="utf-8") as f:
        return [xpath for xpath in (line.strip() for line in f) if xpath and not xpath.startswith("#")]


def _choose_mode(file_args, file_path: Path, xpaths_list: list[str], detected_kinds: dict) -> str | None:
    """Set ``file_args.alto`` for one file; return why the file cannot be translated, or None.

    A mode the caller named (``--alto``, ``--xpaths``, ``--formats``) is kept, with a warning
    when the file's root element says otherwise. Without one, the root element decides
    (``utils.xml_kind``, the function ``/translate`` uses for an upload sent without
    ``is_alto``), and the decision is recorded per document in the paradata.
    """
    try:
        kind = xml_kind(file_path)
    except (ValueError, OSError) as exc:
        if file_args.mode_explicit:
            return None  # the chosen mode reports the file's own error, as before
        return f"cannot tell ALTO from a metadata record: {exc}"
    if file_args.mode_explicit:
        if (kind == XML_KIND_ALTO) != bool(file_args.alto):
            print(
                f"[WARN] {file_path.name}: its root element makes it {kind}, but this run translates it as "
                f"{'ALTO' if file_args.alto else 'a metadata record'} (--alto, --xpaths and --formats decide); "
                "leave them out to let each file decide."
            )
        return None
    file_args.alto = kind == XML_KIND_ALTO
    detected_kinds[canonical_doc_id(file_path)] = kind
    if not file_args.alto and not xpaths_list:
        return "a metadata record, and no XPath targets were given (--xpaths FILE, one XPath per line)"
    return None


# ── Process exit codes ────────────────────────────────────────────────────────
# main() used to `return` on every failure path with no sys.exit anywhere, so the
# process exited 0 whatever happened: a Kubernetes Job or cron wrapper around the
# batch image reported SUCCESS for a run that translated nothing. These mirror the
# vocabulary the ecosystem already publishes for its agent-skill clients
# (atrium-project docs/agent_skill_strategy.md): 0 ok, 1 usage/input, and a
# distinct code per outcome a caller would want to branch on.
class XsdStrictError(Exception):
    """A translation that does not validate against the XSD under --xsd-strict / xsd_strict."""


def xsd_error_text(output_path: Path, schema) -> str:
    """The validator's messages for a translated file, as ``utils.validate_xml_with_xsd`` gives them."""
    from lxml import etree

    try:
        tree = etree.parse(str(output_path), etree.XMLParser(resolve_entities=False, no_network=True))
    except Exception as exc:  # the translation was written by this run; unreadable is a defect
        return f"the translated file cannot be read back: {exc}"
    _, errors = validate_xml_with_xsd(tree, schema)
    return errors


EXIT_OK = 0
EXIT_USAGE = 1  # bad arguments, missing input path, unloadable XSD
EXIT_NO_INPUT = 2  # arguments were fine; nothing matched the allowed formats
EXIT_FAILED = 3  # one or more documents failed to process


def main() -> int:
    """Run the batch pipeline; return a process exit code (see EXIT_* above)."""
    args, config = parse_arguments()

    print(f"\n{'=' * 60}")
    print(" ATRIUM XML TRANSLATOR ".center(60, "="))
    print(f"{'=' * 60}")

    input_path = args.input_path
    if not input_path or (not input_path.is_dir() and not input_path.is_file()):
        print("[ERROR] Input path does not exist. Provide a valid file or directory.")
        return EXIT_USAGE

    # `-o <file>.xml` with one input names the translated file itself; it used to be created as a
    # DIRECTORY of that name, with the translation inside (atrium-project#72). Anything else is
    # the output directory, as before.
    output_file_override = None
    named_one_file = input_path.is_file() and input_path.suffix.lower() != ".txt"
    if named_one_file and args.output is not None and args.output.suffix.lower() == ".xml" and not args.output.is_dir():
        output_file_override = args.output
        out_dir = args.output.parent
    else:
        out_dir = args.output or Path.cwd() / f"translated_{args.target_lang}"
    out_dir.mkdir(parents=True, exist_ok=True)
    is_batch = input_path.is_dir() or (input_path.suffix == ".txt")

    with ParadataLogger(
        program="translator",
        config=_build_paradata_config(args, config),
        paradata_dir=str(out_dir / "paradata"),
        output_types=["xml", "csv", "json"],
        # para_config.txt beside this file, as the service finds it: read from the working
        # directory, a run started elsewhere recorded version "unknown" and UNKNOWN licences.
        config_dir=str(Path(__file__).resolve().parent),
    ) as _logger:
        # The vocabulary, a local XSD and the field list: parameters, by file name and SHA-512.
        for key, value in run_file_parameters(
            vocabulary=getattr(args, "vocabulary", None), xsd=args.xsd, xpaths=getattr(args, "xpaths", None)
        ).items():
            _logger.set_parameter(key, value)
        if args.mode_explicit and not args.alto and not args.xpaths:
            print("[ERROR] Specify either the --alto flag or the field list with --xpaths FILE.")
            return _refused(_logger)

        # The field list comes with each metadata job, as the service's `xpaths` field does. A
        # metadata run whose list names no file, or holds no XPath, is refused before anything is
        # translated, as the service refuses it (422 `missing_xpaths`): it used to copy every
        # record untranslated and exit 0.
        xpaths_list: list[str] = []
        if args.xpaths is not None:
            if args.xpaths.is_file():
                xpaths_list = _read_xpaths(args.xpaths)
            if not xpaths_list and not args.alto:
                problem = (
                    "holds no XPath (one per line; lines starting with # are comments)"
                    if args.xpaths.is_file()
                    else "names no file"
                )
                print(
                    f"[ERROR] The field list {args.xpaths} {problem}. A metadata run translates the fields "
                    "it lists: pass --xpaths with a file of XPaths, one per line."
                )
                return _refused(_logger)
        bad_xpaths = invalid_xpaths(xpaths_list)
        if bad_xpaths:
            listed = "; ".join(f"{xpath!r}: {reason}" for xpath, reason in bad_xpaths)
            print(
                f"[ERROR] The field list {args.xpaths} has XPath(s) that cannot be evaluated: {listed}. "
                "Fix them (the prefixes are amcr: and oai:); nothing was translated."
            )
            return _refused(_logger)
        if xpaths_list:
            # The field list shaped every metadata translation of the run: a parameter.
            _logger.set_parameter("xpaths", xpaths_list)

        # A batch writes one record per document. One baseline file, or one --document-json-out
        # file, used to serve every document of the batch: each record took the baseline's
        # doc_id, and each overwrote the last (atrium-project#72). In a batch both name directories.
        if is_batch and args.document_json and not Path(args.document_json).is_dir():
            print(
                "[ERROR] --document-json names one baseline record; a batch run takes a directory of them "
                "(<doc_id>.document.json each), or none."
            )
            return _refused(_logger)
        if (
            is_batch
            and args.document_json_out
            and Path(args.document_json_out).suffix.lower() == ".json"
            and not Path(args.document_json_out).is_dir()
        ):
            print(
                "[ERROR] --document-json-out names one record; in a batch run pass a directory, and each "
                "document's record is written there as <doc_id>.document.json."
            )
            return _refused(_logger)

        if args.vocabulary and not Path(args.vocabulary).is_file():
            print(
                f"[ERROR] The vocabulary {args.vocabulary} does not exist. Pass --vocabulary with an existing CSV, "
                "or clear `vocabulary =` in config.txt to translate without one."
            )
            return _refused(_logger)
        # Imported here, like the paradata config's backend imports: the module is the LINDAT client.
        from processors.translator import TranslationError
        from processors.vocab import VocabularyError

        try:
            translator = get_backend(args.backend, vocab_path=args.vocabulary)
        except VocabularyError as exc:
            # Read by the backend: a vocabulary read in part, or not at all, stops the run (D13).
            print(f"[ERROR] {exc}. Fix the file, or clear `vocabulary =` in config.txt to translate without one.")
            return _refused(_logger)
        except (TranslationError, ValueError) as exc:
            print(f"[ERROR] The {args.backend or 'lindat'} backend cannot start: {exc}")
            return _refused(_logger)
        # An explicit pair the backend cannot translate is refused before any file is touched
        # (translator#4); in auto mode, the language a segment falls back to is checked the same way.
        if args.source_lang == "auto":
            pair_source = args.default_source_lang
            pair_hint = "the fallback source language (--default-source-lang, config.txt or DEFAULT_SOURCE_LANG)"
        else:
            pair_source = args.source_lang
            pair_hint = "--source_lang / --target_lang (or source_lang / target_lang in config.txt)"
        pair_problem = language_pair_problem(translator, pair_source, args.target_lang)
        if pair_problem:
            print(
                f"[ERROR] Cannot translate {pair_source} → {args.target_lang}: {pair_problem} "
                f"Change {pair_hint}, or choose another --backend."
            )
            return _refused(_logger)
        # A backend with a model (ct2) loads it and runs one short generation now, as the
        # service does at startup: a model that cannot run stops the run here, with the fix,
        # instead of failing every segment of every file (translator#4).
        warm = getattr(translator, "warm", None)
        if callable(warm):
            try:
                warm()
            except TranslationError as exc:
                print(f"[ERROR] The {args.backend or 'lindat'} backend cannot start: {exc}")
                return _refused(_logger)
        # The backend's settings and the languages it can translate into the target, now that it
        # is up: the run's paradata named them only as "backend-supported" (build_run_config), the
        # service's read them off its warm backend. Rebuilt the same way, so both record the same.
        self_cfg = getattr(_logger, "config", None)
        if isinstance(self_cfg, dict):
            self_cfg.update(
                _build_paradata_config(
                    args,
                    config,
                    translator=translator,
                    allowed_languages=allowed_source_languages(translator, args.target_lang),
                )
            )
        identifier = LanguageIdentifier() if args.source_lang == "auto" else None
        load_error = getattr(identifier, "load_error", None)
        if isinstance(load_error, str) and load_error:
            # Detection was asked for and cannot run: every segment would be translated from the
            # fallback language as if detected. A failed step fails the run (D13, atrium-project#84).
            print(
                "[ERROR] --source_lang auto needs the language-identification model, which could not be "
                f"loaded ({load_error}). Name the source language with --source_lang, or give "
                "the run the model (LANG_ID_MODEL_PATH)."
            )
            return _refused(_logger)
        # One policy for the whole run: which detections are trusted, and what an
        # untrusted one falls back to. The accepted languages are those the backend
        # can actually translate into the target (processors/language.py).
        lang_policy = (
            SourceLanguagePolicy.from_env(
                default=args.default_source_lang,
                allowed=allowed_source_languages(translator, args.target_lang),
            )
            if args.source_lang == "auto"
            else None
        )

        if identifier is not None:
            _logger.log_component("fasttext")

        _components_logged = False
        protected_by_doc: dict[str, int] = {}
        degenerate_by_doc: dict[str, int] = {}
        xsd_verdicts: dict[str, tuple[str, bool]] = {}

        # M2: compile the XSD schema once before the batch loop.
        # The old design re-fetched from the network on every file, which is
        # wasteful and fragile. Any load failure is fatal — abort cleanly here
        # rather than silently skipping validation inside each file's handler.
        xsd_schema = None
        if args.xsd:
            print(f"[INFO] Compiling XSD schema from {args.xsd} …")
            try:
                xsd_schema = load_xsd(args.xsd)
            except Exception as exc:
                print(f"[ERROR] XSD schema load failed: {exc}")
                return _refused(_logger)

        # ── Collect files to process ───────────────────────────────────
        files_to_process: list[Path] = []
        allowed_formats = [fmt.strip() for fmt in args.formats.split(",")]
        # A URL that cannot be downloaded fails the run, as a document that cannot be translated does
        # (D13): it is listed as skipped in the paradata. It used to be left out without a trace.
        failed_downloads: list[str] = []

        def download(url: str, download_dir: Path) -> None:
            local_file = fetch_xml_from_url(url, download_dir)
            if local_file:
                files_to_process.append(local_file)
            else:
                _logger.log_skip(url, f"the download of {url} failed")
                failed_downloads.append(url)

        if input_path.is_file() and input_path.suffix == ".txt" and "txt" in allowed_formats:
            print("[INFO] Text file detected – reading URLs …")
            with open(input_path, "r", encoding="utf-8") as f:
                urls = [line.strip() for line in f if line.strip() and line.startswith("http")]

            download_dir = args.download_dir or (out_dir / "downloaded_inputs")
            download_dir.mkdir(parents=True, exist_ok=True)

            for url in urls:
                print(f"[INFO] Downloading: {url}")
                download(url, download_dir)

        elif input_path.is_dir():
            for fmt in allowed_formats:
                pattern = f"*.{fmt}" if not fmt.startswith(".") else f"*{fmt}"
                files_to_process.extend(f for f in input_path.rglob(pattern) if f.is_file())
            files_to_process = list(dict.fromkeys(files_to_process))

            # A `.txt` in the folder is a list of record URLs, as a `.txt` named on the command
            # line is; it used to be parsed as XML and fail (atrium-project#72).
            url_lists = [f for f in files_to_process if f.suffix.lower() == ".txt"]
            if url_lists:
                files_to_process = [f for f in files_to_process if f not in url_lists]
                download_dir = args.download_dir or (out_dir / "downloaded_inputs")
                download_dir.mkdir(parents=True, exist_ok=True)
                for url_list in url_lists:
                    urls = [
                        line.strip()
                        for line in url_list.read_text(encoding="utf-8").splitlines()
                        if line.strip().startswith("http")
                    ]
                    print(f"[INFO] {url_list.name}: a list of {len(urls)} URL(s), downloaded, not read as XML.")
                    for url in urls:
                        download(url, download_dir)

            # `formats = xml` also matches `*.alto.xml`. In metadata mode an ALTO file
            # matches none of the XPath targets, so it used to be "translated" into an
            # unchanged copy with an empty log and counted as a success — which is how
            # both data_samples/*/xml/ folders came to hold an MTX…_en.alto.xml. ALTO
            # files are translated by ALTO mode; a directory scan in metadata mode
            # leaves them out and says so. (An explicitly named file is still processed.)
            if args.mode_explicit and not args.alto:
                alto_files = [f for f in files_to_process if f.name.lower().endswith(".alto.xml")]
                if alto_files:
                    files_to_process = [f for f in files_to_process if f not in alto_files]
                    print(
                        f"[INFO] Skipping {len(alto_files)} ALTO file(s) (*.alto.xml) in metadata mode; "
                        "translate them with --alto (or formats = alto.xml)."
                    )

        else:
            # A file named without a mode is taken when it is XML; its root element decides how.
            named_xml = not args.mode_explicit and input_path.name.lower().endswith(".xml")
            if named_xml or any(input_path.name.endswith(fmt) for fmt in allowed_formats):
                files_to_process = [input_path]
            else:
                print(f"[WARN] Input file '{input_path.name}' does not match allowed formats: {args.formats}")

        if not files_to_process and not failed_downloads:
            print(f"[WARN] No files found matching allowed formats ({args.formats}).")
            # A non-zero exit: the paradata say failed, not completed with nothing in them (D13).
            _logger.fail(f"no input matched the allowed formats ({args.formats})")
            return EXIT_NO_INPUT

        # ── Process each file ──────────────────────────────────────────
        total_inputs = len(files_to_process) + len(failed_downloads)
        failed_files: list[str] = list(failed_downloads)
        detected_kinds: dict[str, str] = {}

        for i, file_path in enumerate(files_to_process, 1):
            print(f"\n[FILE {i}/{total_inputs}] Processing: {file_path.name}")
            file_args = _file_args(args, file_path, is_batch)
            problem = _choose_mode(file_args, file_path, xpaths_list, detected_kinds)
            if problem:
                print(f"[ERROR] {file_path.name}: {problem}")
                _logger.log_skip(str(file_path), problem)
                failed_files.append(file_path.name)
                continue
            output_file = output_file_override or generate_output_path(file_path, out_dir, args, is_batch=is_batch)

            try:
                success, protected = process_single_file(
                    file_path=file_path,
                    output_file=output_file,
                    args=file_args,
                    translator=translator,
                    identifier=identifier,
                    xpaths_list=xpaths_list,
                    _logger=_logger,
                    xsd_schema=xsd_schema,
                    lang_policy=lang_policy,
                    name_log=True,
                    xsd_verdicts=xsd_verdicts,
                )
            except ContentLimitError as exc:
                # D13: a limit trimmed, skipped or stopped content. The job fails; what the run
                # produced is not a result, and the paradata say so (action_status: failed).
                print(f"[ERROR] {file_path.name}: {exc}")
                _logger.fail(str(exc))
                return EXIT_FAILED

            if not success:
                failed_files.append(file_path.name)

            if success and not _components_logged:
                # Record the components the *selected* backend actually exercised
                # (issue #4). process_single_file() has already done so before the
                # document record took its licence block; this covers a run with no
                # record path and keeps the run-level paradata independent of it.
                log_backend_components(translator, _logger, detected=identifier is not None)
                _components_logged = True

            if translator.vocabulary:
                # D3: the paradata key must be the same doc_id the record and the CSV log
                # use, or `vocabulary_protected_terms` cannot be joined back to a document.
                # Same derivation as process_single_file's, baseline included — keyed on the
                # page a document was split into, this map joins to nothing.
                doc_name = record_doc_id(file_path, file_args.document_json)
                protected_by_doc[doc_name] = protected
                if getattr(translator, "supports_glossary", False):
                    print(f"[INFO] Prompt glossary: {protected} term(s) applied in {file_path.name}")
                else:
                    print(f"[INFO] Tag-and-Protect: {protected} term(s) protected in {file_path.name}")

            # One line per document instead of one warning per rejected reply: how
            # often the endpoint answered with degenerate output that had to be
            # re-requested. A steady nonzero count on a sequential run is the
            # signature of a broken replica — see eval/lindat_probe.py.
            degenerate = degenerate_replies(translator)
            if degenerate is not None:
                degenerate_by_doc[record_doc_id(file_path, file_args.document_json)] = degenerate
                if degenerate:
                    print(
                        f"[WARN] LINDAT: {degenerate} degenerate reply(ies) re-requested in {file_path.name} "
                        "(recovered unless the CSV log says 'rerun'/'untranslated'; "
                        "check the endpoint with `python -m eval.lindat_probe`)."
                    )

        # The XSD verdict of every record, in one place: the per-file WARNING scrolls away in
        # a long run, and the paradata could not say whether a run's output validated.
        self_cfg = getattr(_logger, "config", None)
        if isinstance(self_cfg, dict):
            self_cfg.update(
                run_outcome_config(
                    protected_by_doc=protected_by_doc,
                    degenerate_by_doc=degenerate_by_doc,
                    xsd_verdicts=xsd_verdicts if xsd_schema is not None else None,
                    xsd_strict=bool(args.xsd_strict),
                )
            )
        if detected_kinds:
            # Which mode each file's root element chose: it shaped the output, so it is a
            # parameter, as in the service (`detected_kind`), never a setting in `config`.
            _logger.set_parameter("detected_kind", dict(detected_kinds))

        if xsd_schema is not None and xsd_verdicts:
            invalid = [(name, doc) for name, (doc, ok) in xsd_verdicts.items() if not ok]
            valid = len(xsd_verdicts) - len(invalid)
            if invalid:
                print(
                    f"[WARN] XSD: {valid}/{len(xsd_verdicts)} record(s) valid; invalid: "
                    f"{', '.join(sorted(doc for _, doc in invalid))}"
                    + (" — counted as failed (--xsd-strict)." if args.xsd_strict else ".")
                )
                if args.xsd_strict:
                    failed_files.extend(name for name, _ in invalid if name not in failed_files)
            else:
                print(f"[INFO] XSD: {valid}/{len(xsd_verdicts)} record(s) valid.")

        # The paradata folder is created when the run STARTS; a long run can outlive
        # it — e.g. git removing the folder once its last tracked record was deleted.
        # Re-create it so the record of a finished run is always written. (Belongs in
        # the vendored atrium_paradata.finalize too; that file is hub-owned.)
        os.makedirs(_logger.paradata_dir, exist_ok=True)
        if failed_files:
            # The run exits 3 below: its paradata say failed, not completed (D13).
            _logger.fail(f"{len(failed_files)} of {total_inputs} document(s) failed")
        _logger.finalize(input_total=total_inputs)

    print(f"\n{'=' * 60}")
    print(" PROCESSING COMPLETE ".center(60, "="))
    print(f"{'=' * 60}\n")

    if failed_files:
        # Per-file failures are caught and logged inside process_single_file so one
        # bad document does not abandon the batch. That is the right behaviour and
        # it stays -- but it must not also be invisible to the caller.
        print(f"[ERROR] {len(failed_files)}/{total_inputs} document(s) failed: {', '.join(failed_files)}")
        return EXIT_FAILED

    return EXIT_OK


if __name__ == "__main__":
    # The batch CLI's handler, as service/api.py configures the service's: without
    # one, the INFO records of utils.process_metadata_xml — the per-file XSD verdict and the
    # "saved" line — are dropped, and LOG_LEVEL does nothing (factor XI, atrium-project#61).
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        stream=sys.stdout,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",  # the services' shape (issue #61)
    )
    sys.exit(main())
