"""
utils.py – metadata XML processing utilities for the ATRIUM translation pipeline.

Security note (review finding #2)
---------------------------------
Every input document is parsed with ``_SECURE_PARSER``, which disables external
entity resolution and network access for DTDs and caps tree size, so the tool is
safe to point at untrusted / semi-trusted XML (including files fetched by URL).
XSD schema documents (an explicit, trusted ``--xsd`` input) are parsed by
``load_xsd`` with a parser that still disables entity resolution, and whose
``xs:import`` / ``xs:include`` targets are resolved by ``_SchemaImportResolver``
(fetched through urllib, never by libxml2's own network code).
"""

import contextlib
import logging
import os
import time
import urllib.request

from lxml import etree

from atrium_document import canonical_doc_id
from processors.language import (
    LanguageTally,
    Resolution,
    SourceLanguagePolicy,
    allowed_source_languages,
    normalise_for_detection,
    resolve_source_language,
)
from processors.limit_notes import note
from processors.quality import degeneration_reason
from processors.translator import DegenerateTranslationError
from tool_limits import LANG_ID_DOCUMENT_CHARS, LANG_ID_SEGMENT_CHARS, TRANSLATION_RERUN_ROUNDS

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# Output mode (issue #46 — the "replace vs append" question)
# ──────────────────────────────────────────────────────────────────────────────
#
# REPLACE is what this tool has always done and stays the default: the source
# text node is overwritten, so the artifact is a monolingual mirror of the input
# and the Czech survives only in the sidecar `_log.csv`.
#
# APPEND keeps the source and adds the translation beside it. For AMCR metadata
# that is a sibling element distinguished by `xml:lang` — the shape AMCR's own
# thesaurus already uses for `heslo` / `heslo_en`, which `load_vocab.py` reads on
# every glossary build. See `agent_dev_logs/digests/46.digest.md`.
#
# The two modes are a genuine fork in the OUTPUT CONTRACT, not a formatting
# preference, which is why the choice is recorded in the run's paradata (its
# `translations` parameter, per document) rather than being left implicit.
OUTPUT_MODE_REPLACE = "replace"
OUTPUT_MODE_APPEND = "append"
OUTPUT_MODES = (OUTPUT_MODE_REPLACE, OUTPUT_MODE_APPEND)
DEFAULT_OUTPUT_MODE = OUTPUT_MODE_REPLACE

#: The XML-namespace `lang` attribute in Clark notation. `xml:lang` is a GLOBAL
#: attribute from the XML namespace rather than anything AMCR declares; the AMCR
#: corpus carries it on its controlled-vocabulary elements (`heslo`, …).
#:
#: The `maxOccurs` question (#46) is answered: AMCR 2.2 does NOT accept the append
#: shape on the free-text fields this tool targets. Validated with `--xsd` against
#: the published schema, the 15 shipped records pass as source and as `replace`
#: output and fail as `append` output, on both halves of the pair — `xml:lang` is
#: not declared on `nazev` / `popis` / `poznamka` / `lokalizace_okolnosti`, and the
#: repeated element is "not expected" there. Append still emits the pair (it is the
#: requested contract, and a consumer may not validate), and warns once per run.
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

#: Namespace fragment of the AMCR schema (`https://api.aiscr.cz/schema/amcr/<ver>/`).
_AMCR_NS_MARKER = "api.aiscr.cz/schema/amcr"

#: One-shot latch for the "append output is not AMCR-valid" warning: once per
#: process (a batch run, or a service worker), not once per record.
_AMCR_APPEND_WARNED = False


def normalize_output_mode(value, *, source="output mode"):
    """Coerce *value* to a member of :data:`OUTPUT_MODES`.

    Falls back to the default with a warning rather than raising: an unreadable
    mode string arriving from a config file or an env var should not take a batch
    run down mid-corpus, and the effective mode is recorded in paradata either
    way, so a run is never ambiguous about what it produced.
    """
    if value is None:
        return DEFAULT_OUTPUT_MODE
    candidate = str(value).strip().lower()
    if not candidate:
        return DEFAULT_OUTPUT_MODE
    if candidate not in OUTPUT_MODES:
        logger.warning(
            "Unknown %s %r; falling back to %r (valid: %s).",
            source,
            value,
            DEFAULT_OUTPUT_MODE,
            ", ".join(OUTPUT_MODES),
        )
        return DEFAULT_OUTPUT_MODE
    return candidate


# ──────────────────────────────────────────────────────────────────────────────
# Degenerate output: validation, flagging and the end-of-document re-run
# ──────────────────────────────────────────────────────────────────────────────
#
# On 2026-09-26 roughly a third of all LINDAT replies came back as one word
# repeated up to ~150 times, nondeterministically. Only the line count of a
# reply was ever checked, so the garbage went into the XML and the CSV. Every
# translated segment now goes through `degeneration_reason`; one that is still
# unusable after the backend's own retries is FLAGGED, re-run once the whole
# document has been processed, and kept as source text if it never recovers.
# See agent_dev_logs/digests/46.digest.md.

#: Per-line status written to the last column of the `_log.csv`.
STATUS_OK = "ok"
#: Flagged during processing and recovered by the end-of-document re-run.
STATUS_RERUN = "rerun"
#: Still degenerate after the re-run: the source text was kept, target left empty.
STATUS_UNTRANSLATED = "untranslated"
#: ``--source_lang auto`` only (translator#52): the segment was identified as a language the
#: backend cannot translate (``processors.language.Resolution.unsupported``) and was translated
#: from the fallback language instead, so its target is likely wrong. It outranks ``rerun``;
#: ``untranslated`` outranks it.
STATUS_UNSUPPORTED_LANG = "unsupported_lang"


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "") or default)
    except (TypeError, ValueError):
        return default


def _rerun_policy() -> tuple[int, float]:
    """``(rounds, cool-down seconds)`` for re-running flagged segments.

    Read per document rather than at import, so a long-running service picks up a
    changed value and a test can set it. ``TRANSLATION_RERUN_ROUNDS=0`` disables
    the re-run: flagged segments are then kept as source straight away.
    """
    rounds = TRANSLATION_RERUN_ROUNDS.get()  # a limit (atrium-project#53), read per document
    delay_s = max(0.0, _env_float("TRANSLATION_RERUN_DELAY_S", 10.0))
    return rounds, delay_s


def _retrying(translator, attempt):
    """A context in which *translator* decodes as end-of-document re-run round *attempt*.

    A backend that offers ``retrying(attempt)`` (CT2: a wider beam) enters it, because a
    deterministic backend asked the same thing again returns the same reply. Round 0, the
    first request of a segment, and a backend without the method (LINDAT, the LLM API, test
    doubles) are left as they are. The method is looked up on the class, so a mock does not
    answer for it.
    """
    if attempt and callable(getattr(type(translator), "retrying", None)):
        return translator.retrying(attempt)
    return contextlib.nullcontext()


def _translate_one(translator, text, src_lang, tgt_lang, attempt=0):
    """Translate ONE segment. Returns ``(translation, None)`` or ``(None, reason)``.

    ``None`` means the backend could not produce a usable translation: it raised
    :class:`DegenerateTranslationError` (after its own retries), or the reply fails
    :func:`degeneration_reason` — which also covers backends and test doubles with
    no guard of their own. Any other exception propagates unchanged: a transport
    failure still skips the whole file, exactly as before.

    *attempt* is 0 for a first request and the round number (1, 2, …) of the
    end-of-document re-run; see :func:`_retrying`.
    """
    try:
        with _retrying(translator, attempt):
            translated = translator.translate(text, src_lang, tgt_lang)
    except DegenerateTranslationError as exc:
        return None, str(exc)
    if not isinstance(translated, str):
        return None, f"backend returned {type(translated).__name__}, not text"
    reason = degeneration_reason(text, translated)
    if reason:
        return None, reason
    return translated, None


# ──────────────────────────────────────────────────────────────────────────────
# Source language (only when --source_lang auto)
# ──────────────────────────────────────────────────────────────────────────────


class _SourceLanguages:
    """Per-document source-language resolution for ``--source_lang auto``.

    Resolves the language of the WHOLE document once (the context for everything
    in it), then each field under the same policy with its own label as a
    hint — see :mod:`processors.language` for the order and for why. With an
    explicit ``--source_lang`` it simply returns that language and detects nothing.
    """

    def __init__(self, src_lang, identifier, translator, tgt_lang, lang_policy, document_text):
        self.auto = src_lang == "auto"
        self.explicit = src_lang
        self.identifier = identifier
        self.tally = LanguageTally()
        #: Segments identified as a language the backend cannot translate, by language (#52).
        self.unsupported = self.tally.unsupported
        self.policy = None
        self.document = None
        if self.auto:
            self.policy = lang_policy or SourceLanguagePolicy.from_env(
                allowed=allowed_source_languages(translator, tgt_lang)
            )
            self.document = resolve_source_language(
                identifier, document_text, self.policy, max_chars=LANG_ID_DOCUMENT_CHARS.get()
            )

    def resolve(self, text, hint=None) -> str:
        return self.resolve_segment(text, hint).lang

    def resolve_segment(self, text, hint=None) -> Resolution:
        """The segment's :class:`Resolution`; with an explicit language, that language as given."""
        if not self.auto:
            return Resolution(self.explicit, "explicit", None)
        window = LANG_ID_SEGMENT_CHARS.get()
        if len(normalise_for_detection(text)) > window:
            # The identifier reads the first `window` characters only (atrium-project#53).
            note(
                LANG_ID_SEGMENT_CHARS,
                "sampled",
                1,
                f"a segment's source language was decided on its first {window} characters",
            )
        resolution = resolve_source_language(
            self.identifier, text, self.policy, hint=hint, context=self.document.lang, max_chars=window
        )
        self.tally.add(resolution)
        return resolution

    def translations_fields(self) -> dict:
        """Extra facts for the Document JSON ``translations`` block (auto runs only).

        ``unsupported_source_langs`` (translator#52): how many segments were identified as each
        language the backend cannot translate, and translated from the fallback language instead.
        """
        if not self.auto:
            return {}
        fields = {"detected_source_lang": self.document.lang}
        if self.unsupported:
            fields["unsupported_source_langs"] = dict(sorted(self.unsupported.items()))
        return fields

    def log(self, log_doc_id, unit) -> None:
        if not self.auto:
            return
        document = self.document
        guess = f", FastText top guess {document.raw[0]} {document.raw[1]:.2f}" if document.raw else ""
        # WARNING when FastText guesses were overridden, so an operator sees at a
        # glance how much the policy had to correct (e.g. "yue×3, krc×1").
        logger.log(
            logging.WARNING if self.tally.overridden else logging.INFO,
            "%s: source language — document %s (%s%s); %s: %s.",
            log_doc_id,
            document.lang,
            document.basis,
            guess,
            unit,
            self.tally.summary(),
        )


# ──────────────────────────────────────────────────────────────────────────────
# Hardened parsers
# ──────────────────────────────────────────────────────────────────────────────

# For untrusted input documents: no external entities, no network DTD fetches.
_SECURE_PARSER = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    load_dtd=False,
    dtd_validation=False,
    huge_tree=False,
)

# ──────────────────────────────────────────────────────────────────────────────
# What an XML input is
# ──────────────────────────────────────────────────────────────────────────────

#: The two kinds of XML the root element tells apart (atrium-project#72). The translator reads
#: metadata records only; an ALTO file is refused (full-text translation is not a pipeline step).
XML_KIND_ALTO = "alto"
XML_KIND_METADATA = "metadata"


def xml_kind(source) -> str:
    """``alto`` when the root element's local name is ``alto`` (any ALTO version or namespace),
    ``metadata`` for any other root: an AMČR record, an OAI-PMH envelope, other XML the XPath
    targets apply to. *source* is a path or the bytes of the document.

    The command line and the service refuse an ALTO file with this one function. The whole
    document is parsed with the hardened parser, so input that is not well-formed is told apart
    here, before any translation: ``ValueError``.
    """
    try:
        if isinstance(source, (bytes, bytearray)):
            root = etree.fromstring(bytes(source), _SECURE_PARSER)
        else:
            root = etree.parse(str(source), _SECURE_PARSER).getroot()
    except etree.XMLSyntaxError as exc:
        raise ValueError(f"not well-formed XML: {exc}") from exc
    if root is None:
        raise ValueError("no root element")
    return XML_KIND_ALTO if etree.QName(root).localname.lower() == "alto" else XML_KIND_METADATA


# ──────────────────────────────────────────────────────────────────────────────
# XSD validation
# ──────────────────────────────────────────────────────────────────────────────


#: The XML namespace's own attributes (`xml:lang`, `xml:space`, `xml:base`,
#: `xml:id`), as a schema. Every schema that uses `xml:lang` imports W3C's
#: `xml.xsd` for them — AMCR 2.2 from `http://www.w3.org/2001/03/xml.xsd` — and that
#: import could never be resolved: lxml 6 bundles libxml2 2.14, which has no HTTP
#: client, so `--xsd https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd` died with
#: "XSD schema load failed" in every environment. It is served from here instead —
#: the four declarations are all any schema takes from it, and w3.org throttles
#: automated fetches of that file anyway.
_XML_NAMESPACE_SCHEMA = b"""<?xml version="1.0"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"
           targetNamespace="http://www.w3.org/XML/1998/namespace">
  <xs:attribute name="lang">
    <xs:simpleType>
      <xs:union memberTypes="xs:language">
        <xs:simpleType><xs:restriction base="xs:string"><xs:enumeration value=""/></xs:restriction></xs:simpleType>
      </xs:union>
    </xs:simpleType>
  </xs:attribute>
  <xs:attribute name="space">
    <xs:simpleType>
      <xs:restriction base="xs:NCName">
        <xs:enumeration value="default"/>
        <xs:enumeration value="preserve"/>
      </xs:restriction>
    </xs:simpleType>
  </xs:attribute>
  <xs:attribute name="base" type="xs:anyURI"/>
  <xs:attribute name="id" type="xs:ID"/>
</xs:schema>
"""

_XML_NAMESPACE_SCHEMA_HOSTS = ("www.w3.org/2001/03/xml.xsd", "www.w3.org/2001/xml.xsd", "www.w3.org/2009/01/xml.xsd")

_XSD_FETCH_TIMEOUT_S = 30


def _fetch(url: str) -> bytes:
    """GET *url* through urllib (honours the process's proxy settings), 30 s timeout."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=_XSD_FETCH_TIMEOUT_S) as response:
        return response.read()


class _SchemaImportResolver(etree.Resolver):
    """Resolves `xs:import` / `xs:include` of a schema without libxml2's network code.

    The XML-namespace schema comes from :data:`_XML_NAMESPACE_SCHEMA`; any other
    ``http(s)`` location is fetched with :func:`_fetch`. Local paths are left to
    libxml2 (``None``), which resolves them against the schema's base URL.
    """

    def resolve(self, system_url, public_id, context):
        if not system_url:
            return None
        if system_url.split("://", 1)[-1] in _XML_NAMESPACE_SCHEMA_HOSTS:
            return self.resolve_string(_XML_NAMESPACE_SCHEMA, context)
        if system_url.startswith(("http://", "https://")):
            return self.resolve_string(_fetch(system_url), context, base_url=system_url)
        return None


def load_xsd(xsd_url_or_path: str) -> "etree.XMLSchema":
    """Fetch and compile an XSD schema into an ``etree.XMLSchema`` object.

    Separating network I/O from per-file validation means the schema is
    fetched exactly once per run rather than once per document (M2).
    Imports and includes are resolved by :class:`_SchemaImportResolver`, and the
    schema is parsed with its own URL as base, so relative ones resolve too.
    Raises on any error so callers can abort the run cleanly.
    """
    if not xsd_url_or_path:
        raise ValueError("xsd_url_or_path must be a non-empty string.")
    parser = etree.XMLParser(resolve_entities=False, huge_tree=False)
    parser.resolvers.add(_SchemaImportResolver())
    if xsd_url_or_path.startswith("http"):
        xmlschema_doc = etree.fromstring(_fetch(xsd_url_or_path), parser, base_url=xsd_url_or_path).getroottree()
    else:
        xmlschema_doc = etree.parse(xsd_url_or_path, parser=parser)
    return etree.XMLSchema(xmlschema_doc)


#: OAI-PMH 2.0: a `GetRecord` / `ListRecords` response wraps each record in
#: `<record><metadata>…</metadata></record>` inside an `<OAI-PMH>` envelope.
_OAI_NS = "http://www.openarchives.org/OAI/2.0/"


def _validation_targets(xml_tree):
    """What to validate: the record(s) inside an OAI-PMH envelope, else the document.

    A record schema such as AMCR's declares `amcr` as its root, not `OAI-PMH`, so
    validating the envelope failed at the root — "No matching global declaration
    available for the validation root" — for every harvested record, including an
    untouched source. Each `oai:metadata` payload is validated as its own document.
    """
    root = xml_tree.getroot() if hasattr(xml_tree, "getroot") else xml_tree
    if root.tag != f"{{{_OAI_NS}}}OAI-PMH":
        return [xml_tree]
    payloads = [
        child for metadata in root.iter(f"{{{_OAI_NS}}}metadata") for child in metadata if isinstance(child.tag, str)
    ]
    if not payloads:
        return [xml_tree]
    return [etree.ElementTree(etree.fromstring(etree.tostring(payload))) for payload in payloads]


def validate_xml_with_xsd(xml_tree, xmlschema: "etree.XMLSchema") -> tuple:
    """Validate *xml_tree* against a precompiled *xmlschema*.

    Accepts an ``etree.XMLSchema`` produced by :func:`load_xsd` rather than a
    URL or path, so the caller controls when and how often the schema is
    compiled.
    """
    try:
        errors = []
        for target in _validation_targets(xml_tree):
            if not xmlschema.validate(target):
                errors.extend(str(entry) for entry in xmlschema.error_log)
        if not errors:
            return True, ""
        return False, "\n".join(errors)
    except Exception as e:
        return False, f"Validation error: {e}"


# ──────────────────────────────────────────────────────────────────────────────
# Metadata XML processing
# ──────────────────────────────────────────────────────────────────────────────

_AMCR_NS_FALLBACK = "https://api.aiscr.cz/schema/amcr/2.2/"


#: The prefixes a field list may use: AMČR's and the OAI-PMH envelope's, as `_resolve_namespaces` maps them.
XPATH_PREFIXES = {"amcr": _AMCR_NS_FALLBACK, "oai": _OAI_NS}


def invalid_xpaths(xpaths) -> list:
    """The XPaths of a field list that cannot be evaluated, each with lxml's reason: a syntax error, or a
    prefix other than ``amcr`` and ``oai``. A list naming such a field is refused before anything is
    translated (D13): skipping the field would hand back a record with a requested field left in the
    source language and a run that says it succeeded. An XPath that is valid but matches nothing in a
    record is not an error: the record simply lacks that field."""
    probe = etree.Element("probe")
    problems = []
    for xpath in xpaths:
        try:
            etree.XPath(xpath, namespaces=XPATH_PREFIXES)(probe)
        except etree.XPathError as exc:
            problems.append((xpath, str(exc)))
    return problems


def _resolve_namespaces(root) -> dict:
    xpath_ns: dict = {}

    for elem in root.iter():
        for prefix, uri in (elem.nsmap or {}).items():
            if not uri:
                continue
            if "amcr" in uri and "amcr" not in xpath_ns:
                xpath_ns["amcr"] = uri
            if "OAI-PMH" in uri and "oai" not in xpath_ns:
                xpath_ns["oai"] = uri
        if "amcr" in xpath_ns and "oai" in xpath_ns:
            break

    if "amcr" not in xpath_ns:
        xpath_ns["amcr"] = _AMCR_NS_FALLBACK
        print(f"[WARN] AMCR namespace not detected in document; falling back to '{_AMCR_NS_FALLBACK}'.")

    return xpath_ns


def _append_translation_sibling(elem, translated, src_lang, tgt_lang):
    """Insert a translated sibling straight after *elem*, keeping the source intact.

    The shape follows AMCR's own multilingual convention: the same tag, the same
    attributes, distinguished by `xml:lang`. AMCR's thesaurus records a concept as
    `<heslo xml:lang="cs">` beside `<heslo_en>` under one `@id`, and
    `load_vocab.py:124-134` reads exactly that pair on every glossary build — so
    this repo already CONSUMES append-shaped AMCR data while, in replace mode, it
    emits replace-shaped output.

    Attributes are copied rather than dropped. For the controlled-vocabulary
    elements that carry `id="HES-…"`, the id identifies the CONCEPT, not the
    string, so the English sibling belongs under the same one — dropping it would
    leave the translation unattributable. `xml:lang` is the single exception: it
    is overwritten with the target language, which is the whole point of the pair.

    Returns the new element, or ``None`` when an equivalent sibling is already
    present (see :func:`_already_appended`).
    """
    if _already_appended(elem, tgt_lang):
        return None

    sibling = etree.Element(elem.tag, nsmap=elem.nsmap)
    for key, value in elem.attrib.items():
        if key != XML_LANG:
            sibling.set(key, value)
    sibling.set(XML_LANG, tgt_lang)
    sibling.text = translated

    # Carry the source element's trailing whitespace onto the new node so the
    # inserted line inherits the document's existing indentation. `pretty_print`
    # is deliberately OFF for this writer (finding #10), so whitespace is ours to
    # get right rather than the serialiser's.
    sibling.tail = elem.tail

    # A bilingual pair is only self-describing if BOTH halves are labelled. The
    # three free-text fields this tool targets (nazev/popis/poznamka) carry no
    # `xml:lang` in any of the 15 shipped AMCR samples, so without this the output
    # would assert English on one element and nothing on its Czech twin.
    if not elem.get(XML_LANG) and src_lang and src_lang != "auto":
        elem.set(XML_LANG, src_lang)

    elem.addnext(sibling)
    return sibling


def _already_appended(elem, tgt_lang) -> bool:
    """True when *elem* is itself a translation, or already has one beside it.

    This is the idempotency guard the tool has never had. In replace mode,
    re-running over an `_en` output silently re-translates English into English —
    with an explicit `--source_lang` there is not even language detection to
    notice. Append mode can do better because its output is self-describing: the
    `xml:lang` marker that makes the pair readable also makes a second pass a
    no-op instead of a duplicate.
    """
    if elem.get(XML_LANG) == tgt_lang:
        return True
    nxt = elem.getnext()
    return nxt is not None and nxt.tag == elem.tag and nxt.get(XML_LANG) == tgt_lang


def _metadata_record_text(root, xpaths, xpath_ns) -> str:
    """All targeted field texts of a record, joined — the sample its language is resolved from."""
    texts = []
    for xpath in xpaths:
        try:
            found = root.xpath(xpath, namespaces=xpath_ns)
        except etree.XPathError:
            continue
        for elem in found if isinstance(found, list) else []:
            text = getattr(elem, "text", None)
            if isinstance(text, str) and text.strip():
                texts.append(text.strip())
    joined = " ".join(texts)
    limit = LANG_ID_DOCUMENT_CHARS.get()
    if len(joined) > limit:
        note(
            LANG_ID_DOCUMENT_CHARS,
            "sampled",
            1,
            f"the record's source language was decided on the first {limit} of its {len(joined)} characters",
        )
    return joined[:limit]


def _write_metadata_translation(elem, translated, src_lang, tgt_lang, output_mode) -> int:
    """Apply one field's translation in the chosen mode; returns 1 if a sibling was appended."""
    if output_mode == OUTPUT_MODE_APPEND:
        return 1 if _append_translation_sibling(elem, translated, src_lang, tgt_lang) is not None else 0
    elem.text = translated
    return 0


def _rerun_flagged_metadata(flagged, translator, tgt_lang, output_mode, log_doc_id) -> int:
    """End-of-document re-run of metadata fields flagged as degenerate.

    After the whole record has been processed, wait ``TRANSLATION_RERUN_DELAY_S`` and
    re-request each flagged field on its own, for ``TRANSLATION_RERUN_ROUNDS`` rounds (decoded
    differently in each, where the backend can: :func:`_retrying`). A
    recovered field is written as usual and logged ``rerun``; a field that never
    recovers keeps its source text — replace mode leaves it as it was, append mode
    adds no sibling — and is logged ``untranslated`` with an empty target.
    Returns how many siblings were appended.
    """
    rounds, delay_s = _rerun_policy()
    logger.warning(
        "%s: %d field(s) were flagged during processing; re-running them (%d round(s), %.1f s cool-down).",
        log_doc_id,
        len(flagged),
        rounds,
        delay_s,
    )
    appended = 0
    recovered = 0
    for attempt in range(1, rounds + 1):
        todo = [item for item in flagged if not item.get("done")]
        if not todo:
            break
        if delay_s > 0:
            time.sleep(delay_s)
        for item in todo:
            translated, reason = _translate_one(translator, item["text"], item["lang"], tgt_lang, attempt)
            if translated is None:
                item["reason"] = reason
                continue
            appended += _write_metadata_translation(item["elem"], translated, item["lang"], tgt_lang, output_mode)
            item["row"][4] = translated
            item["row"][5] = STATUS_RERUN
            item["done"] = True
            recovered += 1

    untranslated = 0
    for item in flagged:
        if item.get("done"):
            continue
        untranslated += 1
        item["row"][5] = STATUS_UNTRANSLATED
        logger.warning(
            "%s: %s is still degenerate after the re-run (%s); its source text is kept: %.80r",
            log_doc_id,
            item["row"][2],
            item["reason"],
            item["text"],
        )
    logger.warning(
        "%s: %d flagged field(s) recovered on the re-run, %d left untranslated (source text kept).",
        log_doc_id,
        recovered,
        untranslated,
    )
    if untranslated:
        # A field left in the source language is not a translation: the note raises
        # ContentLimitError and the job fails (D13, atrium-project#84). It used to be an HTTP
        # 200 with a `skipped` note (atrium-project#53).
        note(
            TRANSLATION_RERUN_ROUNDS,
            "skipped",
            untranslated,
            "field(s) still degenerate after the backend's retries and the re-run kept their source text",
        )
    return appended


def _declares_amcr(root) -> bool:
    """True when the document itself binds the AMCR namespace (not the lookup fallback)."""
    return any(_AMCR_NS_MARKER in (uri or "") for elem in root.iter() for uri in (elem.nsmap or {}).values())


def _warn_amcr_append_is_not_schema_valid() -> None:
    """Once per process: an appended AMCR record does not validate against AMCR 2.2."""
    global _AMCR_APPEND_WARNED
    if _AMCR_APPEND_WARNED:
        return
    _AMCR_APPEND_WARNED = True
    logger.warning(
        "Append mode on AMCR records: the output does NOT validate against the AMCR 2.2 schema — "
        "xml:lang is not declared on the free-text fields and the repeated element is not allowed "
        "there. Use --output-mode replace where a schema-valid AMCR record is required."
    )


def process_metadata_xml(
    input_path,
    output_path,
    xpaths,
    translator,
    src_lang,
    tgt_lang,
    xsd_schema=None,
    csv_writer=None,
    identifier=None,
    facts=None,
    backend=None,
    doc_id=None,
    output_mode=DEFAULT_OUTPUT_MODE,
    lang_policy=None,
):
    output_mode = normalize_output_mode(output_mode)
    try:
        tree = etree.parse(str(input_path), parser=_SECURE_PARSER)
        root = tree.getroot()
        xpath_ns = _resolve_namespaces(root)

        # With --source_lang auto the record's own language is resolved first, from
        # all of its targeted fields together: a field too short or too ambiguous to
        # judge on its own inherits it (see processors/language.py).
        record_text = _metadata_record_text(root, xpaths, xpath_ns) if src_lang == "auto" else ""
        languages = _SourceLanguages(src_lang, identifier, translator, tgt_lang, lang_policy, record_text)

        # D3 (atrium-project#10): the CSV log's `file` column carries the SAME doc_id the
        # caller keyed the document record on, passed in rather than re-derived per row.
        # main.py already computed it via canonical_doc_id(); the old inline
        # `input_path.name.split(".")[0]` was a third independent derivation of the same
        # value, which is how a multi-dot filename ends up logged under one id and recorded
        # under another. `doc_id=None` (a direct caller, e.g. a unit test) still derives it —
        # through the shared function, never by hand.
        log_doc_id = doc_id or canonical_doc_id(input_path)

        appended = 0
        skipped_existing = 0
        # The QA log is buffered and written once at the end, in document order,
        # because a flagged field only gets its final value after the re-run.
        rows = []
        flagged = []
        # Rows of fields identified as a language the backend cannot translate (#52).
        unsupported_rows = []

        for xpath in xpaths:
            try:
                elements = root.xpath(xpath, namespaces=xpath_ns)
                for elem in elements:
                    original_text = elem.text
                    if not original_text or not original_text.strip():
                        continue

                    # Issue #46, the big question, decided here and nowhere else.
                    # REPLACE overwrites the Czech text node; APPEND leaves it and
                    # inserts a `xml:lang`-marked sibling beside it. Everything
                    # upstream of this point is identical in both modes.
                    if output_mode == OUTPUT_MODE_APPEND and _already_appended(elem, tgt_lang):
                        # Second pass over an already-appended document: skip the
                        # API call entirely rather than translate and discard.
                        skipped_existing += 1
                        continue

                    # The field's own `xml:lang` (AMCR labels many) is the hint.
                    resolution = languages.resolve_segment(original_text, hint=elem.get(XML_LANG))
                    actual_src_lang = resolution.lang

                    row = [log_doc_id, "", xpath, original_text, "", STATUS_OK]
                    rows.append(row)
                    if resolution.unsupported:
                        unsupported_rows.append(row)

                    translated, reason = _translate_one(translator, original_text, actual_src_lang, tgt_lang)
                    if translated is None:
                        # Degenerate even after the backend's own retries: leave the
                        # field exactly as it is for now and re-run it at the end.
                        flagged.append(
                            {"elem": elem, "text": original_text, "lang": actual_src_lang, "row": row, "reason": reason}
                        )
                        continue

                    appended += _write_metadata_translation(elem, translated, actual_src_lang, tgt_lang, output_mode)
                    row[4] = translated

            except etree.XPathError as e:
                # The list is checked before the run (`invalid_xpaths`), so this is a field the record
                # cannot answer: fail the document rather than skip a requested field (D13).
                raise ValueError(f"{log_doc_id}: the XPath {xpath!r} cannot be evaluated: {e}") from e

        if flagged:
            appended += _rerun_flagged_metadata(flagged, translator, tgt_lang, output_mode, log_doc_id)

        # A field translated from the fallback language says so (#52); one kept as source says that.
        for row in unsupported_rows:
            if row[5] != STATUS_UNTRANSLATED:
                row[5] = STATUS_UNSUPPORTED_LANG

        if csv_writer:
            for row in rows:
                csv_writer.writerow(row)

        languages.log(log_doc_id, "fields")

        # Record schema 2.0 (atrium-project#84): the translator writes nothing into the document
        # record. `translations` and `entities[].translation_en` stay declared and reserved, not in
        # the pilot (atrium-project#70); what shaped this translation goes to the run's paradata
        # through `facts` (main._record_translation_facts), with no field text.
        if output_mode == OUTPUT_MODE_APPEND:
            logger.info(
                "%s: append mode wrote %d translated sibling(s); %d field(s) already carried one.",
                log_doc_id,
                appended,
                skipped_existing,
            )
            if appended and _declares_amcr(root):
                _warn_amcr_append_is_not_schema_valid()

        if facts is not None:
            facts.update(
                {
                    "source_lang": src_lang,
                    "target_lang": tgt_lang,
                    "backend": backend or "lindat",
                    # #46: which shape this artifact actually has: a consumer that finds
                    # English in a field needs to know whether the Czech was kept beside it
                    # or overwritten.
                    "output_mode": output_mode,
                    # With --source_lang auto, "auto" says nothing about the document;
                    # the language it was resolved to does.
                    **languages.translations_fields(),
                }
            )

        is_valid = None  # the XSD verdict, returned to the caller; None without a schema
        if xsd_schema:
            logger.info("%s: validating %s against XSD …", log_doc_id, output_path.name)
            is_valid, error_log = validate_xml_with_xsd(tree, xsd_schema)
            if is_valid:
                logger.info("%s: XSD validation passed for %s", log_doc_id, output_path.name)
            else:
                logger.warning("%s: XSD validation failed for %s:\n%s", log_doc_id, output_path.name, error_log)

        # pretty_print is intentionally OFF: it reflows whitespace and can perturb
        # significant whitespace in mixed-content elements (finding #10). Leaving
        # it off keeps the output diff minimal against the source tree.
        tree.write(
            str(output_path),
            encoding="utf-8",
            xml_declaration=True,
            pretty_print=False,
        )
        logger.info("%s: saved metadata translation → %s", log_doc_id, output_path)
        return is_valid

    except Exception as e:
        logger.error(
            "%s: failed to process metadata XML '%s': %s", doc_id or canonical_doc_id(input_path), input_path, e
        )
        raise
