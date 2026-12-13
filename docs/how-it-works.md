# How the translator works

For anyone who wants to understand what the translator does to a document, and why its output looks the way it
does. It answers how the source language is chosen, how replies are checked, how vocabulary terms are kept, and what
the three backends are. The flags and settings are in
[the command-line reference](reference/cli.md) and [configuration.md](configuration.md).

On this page: [Two entry points](#one-core-two-entry-points) · [The processing flow](#the-processing-flow) ·
[Where the output goes](#where-the-output-goes) · [Source language](#source-language-identification) ·
[Chunking](#chunking) · [The degenerate-output guard](#the-degenerate-output-guard) ·
[Translating a record](#translating-a-record) · [Vocabulary protection](#vocabulary-protection) ·
[The three backends](#the-three-backends) · [Design limits](#design-limits)

## One core, two entry points

The translator runs as a batch command line and as an HTTP service, with the same processing behind both:

- **The batch CLI, `main.py`,** is made for large directories of documents. It writes a translated file, a
  translation log and a document record per document, and one paradata record per run.
- **The service, `service/api.py`,** is a FastAPI application whose `POST /translate` calls the same
  `main.process_single_file()` the CLI uses, without a second copy of the logic or of the model registry. It bounds
  every upload and request, and returns each call's provenance in its JSON and multipart answers
  ([service/README.md](../service/README.md)). Where the two still differ, and why:
  [usage.md](usage.md#the-command-line-and-the-service).

## The processing flow

1. **Routing.** A file whose root element is `<alto>` is refused (`utils.xml_kind`): the translator translates
   metadata records only.
2. **Extraction.** The namespaces are extracted from the whole tree (needed for OAI-PMH envelopes and custom
   wrappers), and the elements the XPaths name are found. Any well-formed XML works.
3. **Language identification** (only with `--source_lang auto`): the record's language first, then each field
   ([Source-language identification](#source-language-identification)).
4. **Vocabulary protection** (when a vocabulary is loaded): with LINDAT, multi-word phrases are matched first, then
   single words by their UDPipe lemma, with a guard for grammatical number; matched terms become placeholders the
   model passes through, and are restored afterwards. The language-model backends get a glossary instead
   ([Vocabulary protection](#vocabulary-protection)).
5. **Chunking and translation.** Long texts are split at sentence boundaries ([Chunking](#chunking)), and every
   reply is checked against its source ([The degenerate-output guard](#the-degenerate-output-guard)).
6. **Write back.** Each field is replaced, or followed by its translation ([Translating a record](#translating-a-record)).
7. **Output.** The translated `.xml` keeps every original tag and namespace. A per-document `_log.csv` pairs source
   and translation for review, and the run's paradata record what it read, what it wrote and what it used. The
   document record gets nothing (record schema 2.0). The output can be validated against an XSD ([outputs](reference/outputs.md)).

## Where the output goes

In the AMČR pilot the translator is not a stage of the document pipeline. It is a record-level job, run on
archiving: AMČR sends a record's `metadata` distribution with the list of fields to translate, and the translator
answers with `metadata-en`. Its paradata name the two by SHA-512, record the field list as a
parameter and carry no field text. The hub's
[pipelines page](https://ufal.github.io/atrium-project/pipelines/) shows where the job sits.

## Source-language identification

With `--source_lang auto` the pipeline never uses a raw FastText guess. On a real run over Czech OCR text, FastText
answered `krc`, `yue`, `bod`, `epo` and `swh` for short fragments (names, numbers, "Objednatel:"), and every such
guess used to become the fragment's source language, for which UDPipe had no model. Whenever detection could not run
at all, the answer was `en`, the *target*, so the text was returned untranslated.

`processors/language.py::resolve_source_language` decides instead, taking the first rule that applies:

| #   | Basis      | Used when                                                                                                                                                                                       |
|-----|------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| 1   | `detected` | the text has at least `LANG_ID_MIN_LETTERS` (20) letters, and one of FastText's top-5 candidates scores at least `LANG_ID_MIN_CONFIDENCE` (0.5) **and** is a language the backend can translate |
| 2   | `hint`     | the field's own label (`xml:lang`) names a language the backend can translate                                                                                                                   |
| 3   | `context`  | the language of the whole record, resolved once, up front, by rule 1 over its first `LANG_ID_DOCUMENT_CHARS` (20,000 by default) characters                                                     |
| 4   | `default`  | the default source language: `--default-source-lang` → `default_source_lang` (config.txt) → `DEFAULT_SOURCE_LANG` → `cs`                                                                        |

"Can translate" is derived from the backend: for LINDAT, the source side of every model pair that ends in the
target language (`cs, de, fr, pl, ru, uk` for English), plus the target itself, so a field already in English is
left as it is. For `openai_compatible` it is the languages listed in `LLM_LANGUAGES`.
`LANG_ID_LANGUAGES` narrows the set further. A segment longer than `LANG_ID_SEGMENT_CHARS` (2,000) is judged on its
first characters (a `sampled` note).

The detection model is `facebook/fasttext-language-identification`. Its ISO 639-3 labels are mapped to the ISO
639-1 codes the backends and UDPipe use (`ces→cs`, `slk→sk`, `deu→de`, `eng→en`, …), for 43 languages: those of
Europe that FastText distinguishes, plus Latin, Esperanto and Hindi. A label outside the map is never used as a
language code. Only letters are scored: the text is lower-cased and everything that is not a letter becomes a
space, since digits and punctuation are most of an OCR fragment and none of its language. If the model cannot be
loaded, nothing is detected and rules 2–4 decide; the service reports it on `GET /health?deep=true`.

Each record logs one line of what happened, as a warning when FastText guesses were overridden (an example):

```text
C-TX-000000101: source language — document cs (detected, FastText top guess cs 0.98);
  fields: cs 2 (context 1, detected 1); de 1 (hint 1).
```

**A language the backend cannot translate.** When FastText is confident (at least
`LANG_ID_MIN_CONFIDENCE`, on a text of at least `LANG_ID_MIN_LETTERS` letters) that a segment is a real language the
backend cannot translate (Latin taxa, a Hungarian passage on LINDAT), and no translatable candidate scored as well,
the segment still falls back through rules 2–4 and is translated from that language, but it is reported: its
`_log.csv` rows say `unsupported_lang`, the paradata count it per document (`unsupported_source_langs` in the
`translations` parameter, `{"hu": 1, "la": 2}`), and the document's log line ends with `identified as a language the backend cannot
translate, translated from the fallback: la×2, hu×1`. An untrustworthy guess (below the threshold, an exotic
FastText label such as `yue`, a text too short to judge) is not reported. A backend that does translate the
language (an LLM listing it in `LLM_LANGUAGES`) simply uses the detection.

The resolved document language (`detected_source_lang`) and the policy are recorded in the paradata.

**On a single-language corpus, pass `--source_lang cs`.** No detection runs, and the CC BY-NC FastText model is not
loaded ([licences](reference/licences.md)).

**An explicit pair is checked before anything is translated.** A source and target the backend cannot translate is
refused, never rerouted: the CLI exits 1 and the service answers 422 with `cause` `unsupported_language_pair`, each
naming the pairs the backend offers. With `auto`, the default source language is checked the same way. Codes such as
`CS`, `cs-CZ` or `ces` are read as `cs`. Unchecked, LINDAT translated such a run from Czech into English without a
word ([The three backends](#the-three-backends)).

## Chunking

Texts longer than `TRANSLATION_CHUNK_CHARS` (4,000 characters by default) are split before they are sent. In each
window the highest-priority boundary found wins, tried in strict order: newline (`\n`), then sentence-final
punctuation (`. `, `! `, `? `), then clause punctuation (`; `, `, `), then a word boundary, and a hard cut only for a
single oversized token. Whole sentences stay together, which keeps the model's context and the quality of the
translation; mid-word truncation does not occur. The pieces are re-joined with a line break and the split is
recorded (a `split` note in `limits_applied`). The same chunker (`processors/chunking.py`) feeds the UDPipe
lemmatiser.

## The degenerate-output guard

A backend can answer HTTP 200 with something that is not a translation. On one refresh of the samples about a
third of all LINDAT replies were one Czech word repeated up to about 150 times (`"pravidla pravidla …"`), for
one-word headings and whole sentences, and nondeterministically. Nothing looked at the content of a reply, so the
garbage went into the XML and the log. What was found behind it, and how the endpoint is watched:
[LINDAT's replies](evaluation/lindat-replies.md).

Every translated segment is now checked against its own source by `processors/quality.py::degeneration_reason`.
Each rule compares with the source, so dot leaders, number tables and names kept verbatim pass:

| Check         | Rejects                                                                                                  |
|---------------|----------------------------------------------------------------------------------------------------------|
| empty         | no text, for a source with a letter or digit                                                             |
| runaway       | more than three times the source's tokens, plus eight                                                    |
| truncated     | under a fifth of the source's tokens, for a source of ten tokens or more                                 |
| repetition    | a unit of one to three tokens repeated four or more times in a row, more than the source repeats it      |
| dominance     | one token filling half the output and at least six times, where it does not in the source                |
| all identical | a multi-token output that is one token over and over, for a source that is not                           |
| mixed script  | a word that mixes Latin and Cyrillic letters, such as `Ostrůв`                                           |

What happens to a rejected reply:

1. **Backend re-request.** `LindatTranslator` re-requests a degenerate reply up to `LINDAT_GUARD_RETRIES` times
   (default 2), the first time **immediately**, then with back-off. The LLM backend rejects it in its own output
   guard (length ratios, `LLM_GUARD_*`).
2. **Flag.** A field that is still unusable is **flagged** and left alone for now.
3. **Re-run during the same document.** After the whole record, the flagged fields are requested again one by
   one, after a cool-down (`TRANSLATION_RERUN_ROUNDS`, default 1; `TRANSLATION_RERUN_DELAY_S`, default 10 s). A
   recovered field is logged `rerun`.
4. **Fail.** A field that never recovers fails the document: the command line stops with exit 3, and the service
   answers 422 `limit_exceeded`. No translation with a field left in the source language is returned.

When anything was flagged, a warning per record says how many fields were flagged, recovered on the re-run and left
untranslated. `main.py` adds one
line per document with the number of LINDAT replies rejected and re-requested (`[WARN] LINDAT: N degenerate
reply(ies) re-requested …`); the paradata of both entry points records the count as `lindat_degenerate_replies`.
The individual rejections are logged at INFO unless the retry fails too.

The guard's rules were calibrated at no false flag on the June samples (1,193 OCR text blocks and 37 metadata
fields), with every looping one caught; the mixed-script rule on the 4,264 logged rows of `data_samples/`, where its one hit
is the `Ostrůв` that a self-hosted run had logged `ok`. Any other `TranslationError` (transport, configuration)
still fails the whole file. How a backend takes part: [the backend interface](development.md#the-backend-interface).

## Translating a record

Any XML that is not ALTO; in practice AMČR records, bare or inside an OAI-PMH `GetRecord` envelope.

1. **Parse safely.** The parser resolves no entities, loads no DTD and makes no network requests, so an uploaded
   file cannot pull in external content.
2. **Find the namespaces.** The whole tree is scanned, recursively, for the namespace URIs; the AMČR and OAI-PMH
   ones are bound to the prefixes `amcr:` and `oai:` whatever prefixes the file itself uses, so the same XPaths
   work on a bare record and on one wrapped in an envelope.
3. **Select the fields.** Each XPath of the job's field list (`--xpaths`, or `xpaths` in the request) is evaluated; every matching element with
   non-empty text is one unit of translation.
4. **Resolve the language, per field.** With `auto`, the record's language is resolved once from all of its
   targeted fields, and each field on its own under the same rules; a field too short or too ambiguous inherits the
   record's language.
5. **Write back.** In `replace` mode the element's text is overwritten. In `append` mode a sibling with the same tag
   and attributes is inserted after it, marked `xml:lang="<target>"`, and the original is marked with its source
   language if it had no `xml:lang`: the bilingual shape AMČR uses for its own thesaurus. Every reply passes the
   [guard](#the-degenerate-output-guard) first; a field that never recovers is left untouched.
6. **Save.** Everything else (other elements, attributes, comments, whitespace) is left as it was; the file is
   written without re-indentation, so a diff against the source shows only the translated fields.

`append` is idempotent: a field that already has a target-language sibling, or is itself one, is skipped without a
request. `--xsd` (the service: `XSD_PATH`) validates the finished file, for an OAI-PMH response each record inside
the envelope, and reports a failure as a warning; strict, as a failed document (exit 3) or a 422. AMČR 2.2 rejects
the `append` shape
([Choose the output mode](usage.md#choose-the-output-mode-replace-or-append)).

## Vocabulary protection

Archaeological terms have fixed English equivalents that a general translation model does not know. The translator
keeps them fixed by one of two mechanisms, chosen by the backend. Without a vocabulary neither runs: no UDPipe call
is made and no lemmatisation is done.

**Tag-and-Protect, with `lindat`.** CUBBITT accepts no glossary, so the terms are shielded from the model:

1. **Multi-word phrase pass.** Phrases containing spaces (`fotografie události`) are matched case-insensitively as
   whole words, never inside a longer word, longest phrase first. **Every** occurrence is replaced with its own
   placeholder and counted in the protected-term statistics. Phrases match on the surface form stored in the CSV,
   not by lemma.
2. **Single-word lemma pass.** The remaining text is lemmatised by the LINDAT UDPipe service, and tokens whose base
   form is in the vocabulary are replaced the same way. Only source languages with a UDPipe model are lemmatised
   ([the models](reference/vocabulary.md#the-lemma-form-by-language)); for any other language this pass is skipped,
   with one warning per language, instead of running the text through the Czech model, whose lemmas would be noise
   that can still collide with a Czech key. A **number-agreement guard** protects only singular or number-neutral
   occurrences; a plural source token is left for the model to inflect, because the vocabulary stores singular
   English terms and freezing one onto a plural would break agreement ("several feature").
3. **Translation.** The tagged text is sent to the translation service; the models leave the placeholders alone.
4. **Restoration.** Every placeholder in the translation is replaced with its vocabulary translation: exactly, then
   case-insensitively, then tolerating spaces the model inserted inside it. Any placeholder debris left over is
   removed before the text is written or logged.

The placeholder is a purely alphabetic marker, `Xtermzzz<N>z`. Earlier versions wrapped terms in `__TERM_N__`, which
the models often mangled at the underscores and digits.

**A glossary in the prompt, with `openai_compatible`.** The vocabulary entries found in the text (at most
`LLM_MAX_GLOSSARY_TERMS`, 40 by default, the longest kept) are sent with the
request as `source = target` lines in the system message, with an instruction to use exactly those terms. No UDPipe
call is needed. `LLM_GLOSSARY_DESCRIPTION_CHARS` (default 0, none) adds each matched term's description,
`kostel = church (description: …)`, as context for the sense; the prompt says it never belongs in the translation.
The vocabulary's format: [reference/vocabulary.md](reference/vocabulary.md).

## The three backends

| Name                   | Class              | Glossary                                       | Configured by                                                                                                                                              |
|------------------------|--------------------|------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `lindat` (the default) | `LindatTranslator` | no; Tag-and-Protect instead                    | `TRANSLATION_URL`, defaulting to LINDAT's CUBBITT API. The model list is read **live** from the API's `/models` and composed as `<src>-<tgt>`              |
| `openai_compatible`    | `LLMTranslator`    | in the prompt, with optional descriptions      | `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`, optional `LLM_PROVIDER`, `LLM_LANGUAGES`, `LLM_EXTRA_BODY`. Raw REST, no vendor SDK; no model id is hard-coded |
| `ct2`                  | `CT2Translator`    | EuroLLM: in the prompt; the NMT families: none | `CT2_MODEL_DIR`, `CT2_MODEL_FAMILY` and the other `CT2_*`; a CTranslate2 model run in the process, CPU or GPU (`requirements-ct2.txt`, the `ct2` image)    |

The selection order is `--backend` → `translation_backend` in config.txt → `TRANSLATION_BACKEND` → `lindat`; an
unknown name raises, with the list of available ones. Every setting: [configuration.md](configuration.md).

**LINDAT stays the default; the self-hosted alternative is Qwen3.8-27B through `openai_compatible`.** The bake-off
found it close to LINDAT on every measured check ([the decision](decisions/backend-choice.md)). **`ct2` runs a model
inside the translator itself**, with no server to call: for a deployment where neither LINDAT nor an LLM server can
be reached. It loads at start-up and runs one short generation, so a model that cannot run stops the service or the
CLI before any record; a degenerate segment's end-of-document re-run is decoded with a wider beam, since the same
greedy request would get the same reply. How to get a model and what each family is good for:
[translation-backends.md](translation-backends.md#a-model-run-locally-ct2). The bake-off is on the
[`research` branch](https://github.com/ufal/atrium-translator/tree/research).

**Which languages.** `lindat` offers the `<src>-<tgt>` pairs the LINDAT API lists, falling back to a built-in list
of six pairs into English (`cs`, `de`, `fr`, `pl`, `ru`, `uk`) when the API cannot be reached; it is Czech-centric
and has, for instance, no `cs-it` or `hu-en`. `openai_compatible` and `ct2` offer the languages in `LLM_LANGUAGES` and
`CT2_LANGUAGES`; each lists nothing unless that is set, so it refuses nothing.

**A pair the backend cannot translate is refused, never rerouted.** LINDAT used to send any pair it has
no model for to `cs-en` without a word, so `cs→it` wrote English into `_it.xml` and `hu→en` translated Hungarian as
Czech. Now `language_pair_problem()` (`processors/language.py`) checks an explicit pair before anything is
translated; LINDAT is held to its exact `src-tgt` models, another backend to `supported_languages()` when that lists
anything. `_basic_translate` raises `UnsupportedLanguagePairError` as the backstop. The narrower a backend's set, the
more `unsupported_lang` rows an `auto` run over mixed material has: LINDAT lacks `la` and `hu`.

Each backend brings its own components and their licences into the run's record
([licences](reference/licences.md)).

## Design limits

These follow from how the tool works:

- **ALTO pages are not translated.** Full-text translation is not part of the tool.
- **AMČR `append` output is not valid AMČR 2.2.** Use `replace` where the record must validate.
- **No RO-Crate is produced by a run.** `atrium_rocrate.py` is a separate step, run over finished records
  ([outputs](reference/outputs.md)).
- **Language coverage is the backend's.** CUBBITT is Czech-centric; other pairs need another backend.
- **`entities[].translation_en` is not produced.** The field stays reserved in the record schema; the translator
  writes nothing into the record.
