---
name: atrium-translator
description: Translates the fields of AMČR metadata records that the job's XPath list names (and, for research, ALTO OCR pages) between languages (Czech-centric, default target English) via the LINDAT/CUBBITT NMT service, preserving the XML structure and returning the translated document as a file. Use this skill to give archival records their English metadata (metadata-en), keeping every tag and namespace intact.
---

# ATRIUM Translator Skill 🌍

This skill provides agent access to the **ATRIUM Translator** service - structure-preserving machine translation
of AMČR metadata records (the record-level job that gives a record its `metadata-en`) and, for research, ALTO OCR
pages, through the LINDAT/CUBBITT NMT API (or a configured LLM backend). It
follows a **server-client** design: a FastAPI server (in `service/`) performs
the translation pipeline, and a zero-dependency client script
(`scripts/atrium_translate.py`) is the only thing the agent calls directly.

## Operational Requirements ⚙️

- **Server**: a running instance is required. Default `http://localhost:8000`;
  override with `--base-url` or the `ATRIUM_TR_URL` environment variable.
- **Client dependencies**: none - `scripts/atrium_translate.py` uses only the
  Python 3 standard library.
- **Server dependencies**: Docker (recommended, compose `api` service) or a
  Python venv with `requirements.txt` + `service/requirements.txt`. The
  translation itself calls the remote LINDAT API - outbound network access is
  required at request time.
- **First launch**: the FastText language-identification model is downloaded;
  warmup is fast compared to the model-heavy siblings, but the first
  translation of a long document still takes minutes. Do **not** treat a slow
  call as failure.
- **Limits**: 50 MB per file; one XML document per request.
- **Readiness**: `GET /health` is liveness (stays 200 while draining); `GET /ready` is the
  orchestrator-facing readiness probe — 503 while warming up or shutting down.

## Modes & languages 🌍

| Mode                      | Input                      | What gets translated                                                                         |
|---------------------------|----------------------------|----------------------------------------------------------------------------------------------|
| Metadata (`--metadata`)   | an AMČR metadata record    | the fields the job's XPath list names (`--xpaths`, required); structure and codes untouched  |
| ALTO (`--alto`, research) | an ALTO OCR page           | every text line; source language detected per `TextBlock` when `--source-lang auto`          |

The root element decides the mode unless one is named. The field list belongs to AMČR and comes with each job; the
service has no default list and refuses a metadata call without one (422 `missing_xpaths`).
`amcr-fields.example.txt` is a template of such a list, not AMČR's. ALTO translation is not part of the AMČR
pilot.

Languages: Czech-centric CUBBITT model pairs (`cs↔en` best quality; additional
pairs such as `de`, `fr`, `pl`, `ru`, `uk` depending on the deployed LINDAT
models - query `GET /info` / the LINDAT models endpoint). `--source-lang auto`
uses FastText detection with an intelligent fallback; the default target is
English. The backend is selected server-side via `TRANSLATION_BACKEND`
(`lindat` default, `openai_compatible` for an LLM adapter).

## Workflows 🪄

### 1. Ensure the server is running

```bash
bash scripts/server.sh          # Docker Compose api service (or local fallback)
bash scripts/server.sh --local  # force local uvicorn (no Docker)
```

Idempotent: exits immediately if GET /ready already answers 200; waits for
first-run warmup.

### 2. Translate

```bash
# AMČR metadata record, Czech → English, the fields of the job's list (saves C-TX-000000101_en.xml)
python3 scripts/atrium_translate.py small_data_samples/C-TX-000000101.xml --xpaths amcr-fields.example.txt \
    --source-lang cs

# Translated XML to stdout (for piping)
python3 scripts/atrium_translate.py small_data_samples/C-TX-000000101.xml --xpaths amcr-fields.example.txt -o -

# ALTO page, for research: autodetect the source, translate to English (saves ..._en.alto.xml)
python3 scripts/atrium_translate.py small_data_samples/sample.alto.xml

# Discover capabilities and limits
python3 scripts/atrium_translate.py --info
```

### 3. A record sent with the file (optional)

Since record schema 2.0 (the hub's
[document schema](https://github.com/ufal/atrium-project/blob/test/docs/document_schema.md)) the translator writes
nothing into a record: `translations` and `entities[].translation_en` are reserved and not in the pilot. A record
sent with the file comes back unchanged, beside the XML in a `multipart/mixed` response; the client writes the XML to
`-o` or the default name and the record to `--document-json-out-file`:

```bash
python3 scripts/atrium_translate.py record.xml --xpaths fields.txt --document-json in.document.json \
    --document-json-out-file out.document.json --paradata-out translate.paradata.json
```

The same answer carries the call's paradata (`--paradata-out`): a Process Run Crate `CreateAction` naming the input
and the translation by SHA-512, with no field text.

### 4. Interpret output

The result is the translated XML document itself, not a report: ALTO
naming is preserved (page.alto.xml → page_en.alto.xml), metadata files get
_<target> suffixed (record.xml → record_en.xml). By default the client
saves under the server-proposed name in the current directory and prints the
path; use -o FILE to choose the path or -o - to stream to stdout.

## Agent Guidelines 🤖

1. Fields: a metadata record needs the job's field list (`--xpaths`); never invent one, and never treat
`amcr-fields.example.txt` as AMČR's list. Let the root element decide the mode unless the user names it.
2. Keep --source-lang auto unless the user names the source language; detection runs per field of a record and per
`TextBlock` of an ALTO page, so mixed-language input is handled.
3. For full request/response schemas, fetch GET /openapi.json from the
running server (Swagger UI at /docs).
4. Exit code 2 (unreachable): start the server (bash scripts/server.sh)
and retry once. Exit code 3 (server error): the client already retried
a 503 or 504, and a 502 that is not final (`upstream_unavailable`: LINDAT
did not answer), three times; a 502 with `reason: null` is final and is
reported at once - check GET /health?deep=true (verifies LINDAT
reachability) and server logs; do not loop.
5. Size limits: files over 50 MB are rejected - split multi-page exports
first, and tell the user you did so.
6. Validate the returned XML parses before handing it downstream; report the
output path rather than inlining large XML into the conversation.
7. ALTO (research): a page with a line whose own translation cannot place its words is refused (422
`limit_exceeded`). `--fast-align` places such lines by word count instead; say so when you use it, since the word
positions are then approximate.
8. Do not bypass the API by importing the pipeline code directly; the service records each call as paradata
(program `translator`, returned beside a record), so translations stay traceable even when invoked by an agent.
9. LINDAT's terms: outputs made through LINDAT's services are not published until their terms are settled
(atrium-project#78); say so when the user intends to publish a translation.

## Acknowledgements & Citations 🙏

The models and dataset are developed within the [ATRIUM](https://atrium-research.eu/)
project at ÚFAL, Charles University, with data hosted on
[LINDAT/CLARIAH-CZ](https://lindat.cz). If you use this service for research, cite the
repository's `CITATION.cff` and the LINDAT dataset record
(https://hdl.handle.net/20.500.12800/1-6184).
