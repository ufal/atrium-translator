# Using the translator

For users and integrators who want to translate their own documents. It answers how to install the translator and how
to run it on ALTO pages and on metadata records. It also covers which output mode to choose, how to use and build the
vocabulary, how to run the Docker images and the service, and what to do when something goes wrong. Every flag is in
[the command-line reference](reference/cli.md); every setting in [configuration.md](configuration.md). Deploying and
operating the service, with every error and limit, is in [service/README.md](../service/README.md).

On this page, by task:

- [Set it up](#set-up-the-translator)
- [Choose ALTO or metadata mode](#choose-alto-or-metadata-mode)
- [Translate AMČR metadata records](#translate-amčr-metadata-records)
- [Translate ALTO pages](#translate-alto-pages), for research and batch use
- [Choose replace or append](#choose-the-output-mode-replace-or-append)
- [Use a vocabulary](#use-a-vocabulary)
- [Build the vocabulary](#build-the-vocabulary)
- [Run it in Docker](#docker-and-compose)
- [Call the HTTP service](#call-the-http-service)
- [Use it with a document record](#with-a-document-record)
- [Call it from a coding agent](#call-it-from-a-coding-agent)
- [Compare the command line with the service](#the-command-line-and-the-service)
- [Fix a problem](#troubleshooting)

## Set up the translator

Python 3.11, the version the images and CI run.

```bash
git clone https://github.com/ufal/atrium-translator.git
cd atrium-translator
python -m venv venv
source venv/bin/activate              # on Windows: venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` installs `fasttext-wheel`, a pre-built FastText, so no C++ compiler is needed where a wheel
exists for your Python. Where none exists, pip builds it from source and needs one.

The repository is not a pip-installable package: every command runs from the repository root, as
`python main.py`. The optional backends have their own requirement files: `requirements-llm.txt` for
`openai_compatible`, `requirements-ct2.txt` for `ct2`. The service needs `service/requirements.txt` as well.

## Choose ALTO or metadata mode

A file's **root element** decides when the command line names no mode. An `<alto>` root (any ALTO version) is
translated as an ALTO page. Any other root is a metadata record, and its XPath targets come with the job: `--xpaths
FILE` on the command line, `xpaths` in a `/translate` request. There is no default list: a metadata run whose list
names no file, or holds no XPath, is refused before anything is translated (exit 1; the service answers 422). Naming
`--alto`, `--xpaths` or `--formats` decides for the whole run instead; a file whose root
says otherwise is still translated in the named mode, with a warning. `/translate` decides the same way, by the
same function (`utils.xml_kind`), when `is_alto` is not sent.

In a folder scanned without a mode flag, config.txt's `formats` only says which files are picked up; each file's
root then decides. A file named on the command line without a mode flag is taken when it is XML, whatever its name.

Also:

- `-o page_en.xml` with **one input file** names the translated file; `-o` with a folder or a URL list is the output
  directory;
- a `.txt` file **inside a folder** is a list of URLs, as a `.txt` named on the command line is;
- in a **batch** (a folder or a URL list), `--document-json` and `--document-json-out` name directories: each
  document's baseline is `<dir>/<doc_id>.document.json` when it exists, and its record is written to
  `<out dir>/<doc_id>.document.json`. One file for a whole batch is refused (exit 1), because its `doc_id` would key
  every record and each record would overwrite the last.

## Translate AMČR metadata records

Metadata mode translates the text of the elements that a list of XPaths names, one per line. It was designed for
[AMČR](https://api.aiscr.cz/) records, bare or in OAI-PMH envelopes, and works with any well-formed XML and any
namespace.

AMČR's production run translates the records in `replace` mode and validates them against AMČR 2.2:

```bash
python main.py ./data_samples/my_documents --xpaths amcr-fields.example.txt --formats xml \
    --source_lang cs --target_lang en --output-mode replace \
    --xsd https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd -o out
```

- **`--formats`.** The shipped config.txt sets `formats = alto.xml`, so a folder scan picks up only `*.alto.xml`.
  A command line with `--xpaths` and no `--formats` scans `xml,txt` instead and is a metadata run.
- **A directory scan in metadata mode leaves `*.alto.xml` files out** and says so; a file named on the command
  line is still processed.
- **`--source_lang cs`** skips language detection, and with it the CC BY-NC FastText model, on a Czech-only
  corpus.
- **`--xsd`** validates each record (inside an OAI-PMH envelope, each `oai:metadata` payload), logs each verdict
  and ends with one `XSD: N/M record(s) valid` line. It warns; with `--xsd-strict` an invalid record counts as a
  failed document (exit 3; its translation is not written, as the service answers 422). The service validates
  against a local `XSD_PATH` set by its deployment.

[amcr-fields.example.txt](../amcr-fields.example.txt) is a template example, not a default and not AMČR's list: AMČR
passes its own list with each job ([aiscr-webamcr#3570](https://github.com/ARUP-CAS/aiscr-webamcr/issues/3570)), and
the commands on this page use the template in its place. It holds ten XPaths: `popis`, `poznamka`, `lokalizace`,
`lokalizace_okolnosti`, `souhrn_upresneni`, two `nalez_*/poznamka`, and the three `lokalita/chranene_udaje/*`
fields. For example:

```text
//amcr:amcr/amcr:dokument/amcr:popis
//amcr:amcr/amcr:dokument/amcr:poznamka
//amcr:amcr/amcr:archeologicky_zaznam/amcr:lokalita/amcr:chranene_udaje/amcr:popis
```

The namespace prefix (`amcr:`) is resolved from the document. The AMČR and OAI-PMH namespace URIs are bound to
`amcr:` and `oai:` whatever prefixes the file uses, so the same XPaths work on a bare record and on one in an
envelope.

**Straight from AMČR.** An input can be a `.txt` file of URLs, one OAI-PMH `GetRecord` request per line, in the shape
of [amcr-inputs.example.txt](../amcr-inputs.example.txt). Its ids are the invented sample records, which AMČR does not
hold: copy the file and put your records' ids in it. Each URL is downloaded to `--download-dir` (default
`<output>/downloaded_inputs`) under a file name reduced to letters, digits, `-` and `_`, and translated like a local
file. A URL that cannot be downloaded, or that AMČR answers with an OAI-PMH error (such as `idDoesNotExist`, which
comes with HTTP 200), fails the run (exit 3) and is listed as skipped in the paradata; the other records are still
translated. `txt` must be among the formats:

```bash
python main.py my-records.txt --xpaths amcr-fields.example.txt --formats xml,txt \
    --source_lang cs --output-mode replace \
    --xsd https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd --target_lang en -o out
```

**Other XML.** For another schema, write your own XPath list and pass it with `--xpaths`:

```text
# my-fields.txt
//tei:TEI/tei:teiHeader/tei:fileDesc/tei:titleStmt/tei:title
//tei:TEI/tei:text/tei:body//tei:p[@type='abstract']
```

```bash
python main.py ./my_xml_files --xpaths my-fields.txt --target_lang en -o out
```

The namespace prefixes that appear in the document are extracted from it; use the same prefixes in your XPaths
as the XML uses.

Each translated file is written to the output directory with a companion `_log.csv`
([the outputs](reference/outputs.md)). Without `-o`, the output directory is config.txt's `output`, a folder of the
committed samples, so the examples on this page pass `-o`.

## Translate ALTO pages

ALTO translation is for research and batch use; it is not part of the AMČR pipeline. An `<alto>` root is enough: without a mode flag each file's root element decides. `--alto`, or `--formats` with
`alto.xml` on the command line, makes the whole run ALTO. ALTO mode translates the `CONTENT` attributes of the
`String` elements and nothing else.

```bash
python main.py ./data_samples/my_documents --alto --formats alto.xml --target_lang en -o out
```

In config.txt, `formats = alto.xml` (the shipped value) only says which files a folder scan picks up. The default
target language is English (`en`).

An example:

- Input: [sample.alto.xml](../data_samples/my_documents/sample.alto.xml), a synthetic two-line page
- Output, `replace`: [sample_en.alto.xml](../data_samples/in-place_translated_files/alto/sample_en.alto.xml)

Each `TextBlock` is translated as a whole, for the quality of the translation. The words are then distributed back
over the `String` elements of each `TextLine`, so the layout of the page is kept. How:
[ALTO dual-pass reconstruction](how-it-works.md#alto-dual-pass-reconstruction).

`--fast-align` places each line's words by its source word count instead of translating each line as an anchor:
far fewer requests, slightly coarser line splits. Without it, a line whose own translation cannot anchor its words
even after the re-run fails the file (exit 3; the service answers 422).

## Choose the output mode: replace or append

A translation can be written into a document in two ways. It is a switch, so a real corpus can settle which one fits
([the decision](decisions/output-mode.md)).

| Mode                | What the output contains                                                                                                                                                                                              |
|---------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `replace` (default) | The source-language field is **overwritten**. The output is a monolingual mirror of the input; the original text survives only in the sidecar `*_log.csv`.                                                            |
| `append`            | The source field is **kept**, and a sibling element carrying `xml:lang="<target>"` is inserted directly after it. The source element is stamped with its own `xml:lang` too, so both halves of the pair are labelled. |

Set it with `--output-mode`, `output_mode` in config.txt, or `OUTPUT_MODE`, in that order of precedence.
`append` follows AMČR's own multilingual convention: an AMČR thesaurus record stores a concept as
`<amcr:heslo xml:lang="cs">` beside `<amcr:heslo_en>` under one `@id`, and `load_vocab.py` reads that pair on
every glossary build.

```bash
python main.py ./data_samples/my_documents \
    --xpaths amcr-fields.example.txt --source_lang cs \
    --output-mode append \
    --xsd https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd -o out_append
```

**AMČR 2.2 does not accept `append` output.** Validated against the published schema, the records are valid as
source and as `replace` output, and **none** is valid as `append` output, for both halves of the pair. The 15 AMČR
records of the [decision](decisions/output-mode.md) gave 15 / 15, 15 / 15 and 0 / 15; the three invented samples
give the same:

| Records                                       | Valid against AMČR 2.2 | Why not                                                                                                                       |
|-----------------------------------------------|------------------------|-------------------------------------------------------------------------------------------------------------------------------|
| `data_samples/my_documents/` (source)         | 3 / 3                  |                                                                                                                               |
| `data_samples/in-place_translated_files/xml/` | 3 / 3                  |                                                                                                                               |
| the same, run with `--output-mode append`     | **0 / 3**              | `xml:lang` is not declared on `nazev` / `popis` / `poznamka` / `lokalizace_okolnosti`; the repeated element is "not expected" |

Leaving `xml:lang` off the pair would not help: the repeated element alone is invalid. Where the output must be a
valid AMČR record, use `replace`. `append` stays available for consumers that read the pair without validating, and
a run that appends to AMČR records logs one warning saying so.

`--xsd` resolves the schema's own imports: AMČR 2.2 imports W3C's `xml.xsd` for `xml:lang`, which is served
locally, since lxml's libxml2 fetches nothing over HTTP. Validation applies to metadata output only.

**ALTO in `append` mode keeps the source and adds the translation as an `ALTERNATIVE`.** Every `String` keeps its
`CONTENT`, so the scanned text and its geometry are untouched. It also gains ALTO's own element for "an alternative
for the word", carrying the same English that `replace` would have written into that box:

```xml
<TextBlock ID="B1" LANG="cs">
  <TextLine ID="L1">
    <String CONTENT="Záchranný" HPOS="…" …><ALTERNATIVE PURPOSE="translation:en">Rescue</ALTERNATIVE></String>
    <String CONTENT="výzkum" HPOS="…" …><ALTERNATIVE PURPOSE="translation:en">archaeological research</ALTERNATIVE></String>
  </TextLine>
</TextBlock>
```

The block keeps, or gains, its **source** `LANG`, because its `CONTENT` is still in the source language; the
translation half is labelled by the `PURPOSE`. The `String` inventory stays one to one with the source. The split
per `String` is still one block translation distributed over the scanned boxes
([ALTO dual-pass reconstruction](how-it-works.md#alto-dual-pass-reconstruction)), not a word-by-word translation.
`PURPOSE` exists on `ALTERNATIVE` from ALTO 2.1 on. ALTO `append` output **is** schema-valid: the source, `replace`
and `append` ALTO samples all validate against ALTO 3.1.

**ALTO in `replace` mode** writes the English into `CONTENT`. It moves any language label the block already carries
(ABBYY writes `LANG="cs"` or `"sk"`) to the target language, so the output does not claim Czech for English text. An
unlabelled input stays unlabelled.

**`append` is idempotent.** Its output describes itself. A second pass over an already translated document skips those
fields, and ALTO blocks that already carry a translation `ALTERNATIVE`, instead of translating English into English.
`replace` output carries no such marker.

The mode is recorded in the run's paradata (the `translations` parameter, per document), so an output always says
which contract produced it.

## Use a vocabulary

A vocabulary keeps domain terms at their agreed translation. Pass a CSV with `--vocabulary`, or name it in
config.txt; the shipped config.txt names the bundled list, so a checkout applies it unless you clear the key:

```bash
python main.py data_samples/my_documents/C-TX-000000101.xml --xpaths amcr-fields.example.txt \
    --vocabulary data_samples/vocabulary.csv --target_lang en -o out
```

```ini
vocabulary = data_samples/vocabulary.csv
```

A `--vocabulary` path that does not exist, or a vocabulary that cannot be read to the end, stops the run (exit 1); a
config.txt key that names a missing file is ignored. Clear `vocabulary =` in config.txt to translate without one.
The service applies a vocabulary only when the deployment sets `VOCABULARY_PATH`.

With the `lindat` backend the terms are protected by Tag-and-Protect, which calls UDPipe to match single words by
lemma. The `openai_compatible` and `ct2` backends get the matching terms as a glossary in the prompt. Without a
vocabulary no UDPipe call is made. How each works:
[Vocabulary protection](how-it-works.md#vocabulary-protection); the CSV format and the lemma forms per language:
[reference/vocabulary.md](reference/vocabulary.md).

## Build the vocabulary

[load_vocab.py](../load_vocab.py) builds the vocabulary CSV, from a release of atrium-keyword-extract or by
harvesting two sources and merging them:

| Source                                    | Endpoint                                                                          | Method                                                                                                     |
|-------------------------------------------|-----------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------|
| [AMČR](https://api.aiscr.cz/)             | `https://api.aiscr.cz/2.2/oai?verb=ListRecords&metadataPrefix=oai_amcr&set=heslo` | OAI-PMH `ListRecords` with resumption token paging; one pair per `heslo` with a Czech and an English label |
| [TEATER](https://teater.aiscr.cz/)        | `https://teater.aiscr.cz/api/graphql`                                             | GraphQL `exportAll` → JSON export, one pair per concept with `cs` and `en` names; `search`-based fallback  |

```bash
python load_vocab.py                                # full harvest, both sources
python load_vocab.py --skip-teater                  # skip one source
python load_vocab.py --skip-amcr
python load_vocab.py --out my_vocab.csv --delay 0.5 # another output path and request delay
```

The merged vocabulary is written to [data_samples/vocabulary.csv](../data_samples/vocabulary.csv) by default; AMČR
entries take precedence over TEATER on a key collision. `--delay` paces both sources: the pause between AMČR pages
and the minimum gap between TEATER requests.

**From a release instead of a harvest.** atrium-keyword-extract owns the project's one
vocabulary and attaches it, CC0, to each of its releases as `atrium-vocabulary-<version>.zip`, with a `.sha256`
beside it. The same CSV can be built from that asset, so the translator's vocabulary is a pinned release rather
than what the live APIs answered on the day of a harvest:

```bash
python load_vocab.py --from-release v1.3.0-beta                     # download, verify the .sha256, write the CSV
python load_vocab.py --from-release v1.3.0-beta --sha256 <digest>   # pin the digest yourself
python load_vocab.py --from-release v1.3.0-beta --asset ./atrium-vocabulary-v1.3.0-beta.zip   # a local copy
python load_vocab.py --from-release v1.3.0-beta --description-chars 0   # no descriptions
```

The pairs are the asset's curated `vocabulary.csv`, keyword-extract's list with its exclusions applied, so the
project curates one list rather than two (agreed with AMČR). Each pair takes the
identity of the concept that won it in the asset's `union_nested.json` (its URI from `amcr_flat.csv` /
`teater_flat.csv`) and that concept's description from `amcr_flat.json` / `teater_flat.json`. An asset that does
not match its checksum, or lacks the curated list or either flat CSV, is refused (exit 3) and the output is left
untouched. A curated pair found in no harvest is kept without provenance and reported.

The committed `vocabulary.csv` is built from `v1.3.0-beta`: 4,715 pairs, 1,961 of them with a description.
`tests/test_vocabulary_pin.py` pins it to that asset by checksum. A newer keyword-extract vocabulary is not adopted
automatically: adopting one is a deliberate change of the CSV, the pin and this paragraph together.

The vocabulary workflow across the tools, from keyword-extract's curation to this CSV, is
[W7 on the hub's pipelines page](https://ufal.github.io/atrium-project/pipelines/#w7--vocabulary-harvesting--review-the-translators-half).

**TEATER's certificate.** `teater.aiscr.cz` has served its TLS certificate without the *RapidSSL TLS RSA CA G1*
intermediate. Then `requests` cannot verify it, and the TEATER harvest logs an SSL error and yields
nothing. Do not disable verification: point `REQUESTS_CA_BUNDLE` at a CA bundle that also contains that
intermediate. `api.aiscr.cz` serves the same intermediate in its full chain
(`openssl s_client -showcerts -connect api.aiscr.cz:443`).

## Docker and Compose

Two images are published, one per entry point. Both are built from the same `Dockerfile` and run as a non-root user
(`atrium`, uid 10001) by default:

| Image                                          | Stage  | Entry point                                        | Purpose      |
|------------------------------------------------|--------|----------------------------------------------------|--------------|
| `ghcr.io/ufal/atrium-translator:<version>`     | `base` | `python /app/container_entrypoint.py /app/main.py` | batch CLI    |
| `ghcr.io/ufal/atrium-translator-api:<version>` | `api`  | `python -m service.api`                            | HTTP service |

`<version>` is the release without its leading `v` (`2.0.0-beta` for release `v2.0.0-beta`), or `latest`. The
`-api` suffix belongs to the image **name**, not the tag: `ghcr.io/ufal/atrium-translator-api:2.0.0-beta`. A tag
such as `atrium-translator:1.6.1-beta-api` is never published. The images carry `data_samples/my_documents/` and
the vocabulary, not the sample outputs, and neither includes the `ct2` dependencies.

The batch image passes its arguments to `main.py` (`docker run IMAGE /data/input --alto …`). Its entry point, the
hub-canonical `container_entrypoint.py`, lets a first argument that names a shell or Python run that program instead
(`docker run IMAGE /bin/sh job.sh`, `docker run IMAGE python3 /app/main.py --help`), so a job script can run in the
image. Only those interpreters run: an input file that happens to be executable is still
translated. `main.py` is found by its absolute path, so the container may start in any working directory.

### Batch translation

Run without arguments, the batch image prints the command-line help (since 2.0.1-beta; before, it ran an ALTO job).

```bash
# AMČR metadata records (./data/input holds the *.xml records, ./data/fields.txt the job's field list; the image
# ships none, so copy amcr-fields.example.txt there to try it): replace mode, validated against AMČR 2.2.
# The service validates against its deployment's XSD_PATH instead.
mkdir -p data/input data/output
docker run --rm --user "$(id -u):0" -v "$PWD/data:/data" \
  ghcr.io/ufal/atrium-translator:<version> \
  /data/input --xpaths /data/fields.txt --formats xml --source_lang cs --target_lang en \
  --output-mode replace --xsd https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd -o /data/output

# ALTO pages, for research use only (not a pipeline step): ./data/input holds the ALTO XML
docker run --rm --user "$(id -u):0" -v "$PWD/data:/data" \
  ghcr.io/ufal/atrium-translator:<version> \
  /data/input --alto --formats alto.xml --target_lang en -o /data/output
```

**Run as yourself, so the container can write `./data`.** The image runs as uid 10001 by default, and `./data`
belongs to you. `--user "$(id -u):0"` runs the container as your uid with group 0; every path the image writes
(`/data`, `/cache`, `$HOME`) is group-0 writable for exactly this. Docker Desktop (macOS, Windows) needs neither.
Under Compose, `./data` is in the clone (`data/.gitkeep`) and the services run as `user: "${ATRIUM_UID:-10001}:0"`:
on Linux, put your uid in `.env` once: `echo "ATRIUM_UID=$(id -u)" >> .env`.

The batch entry point exits **non-zero** on failure: `1` usage, `2` nothing matched the formats, `3` one or more
documents failed. So it can be wrapped in a cron job or a Kubernetes `Job` and monitored
([exit codes](reference/cli.md#exit-codes)).

### Compose

`docker-compose.yml` defines two services, `translator` (batch) and `api` (profile `api`); both read the
repository's `.env` ([Environment variables](configuration.md#environment-variables)). Volumes: `./data:/data`,
`hf-cache:/cache/huggingface` (the Hugging Face cache; the images carry the FastText model in `/opt/models`) and
`./config.txt:/app/config.txt:ro`.

```bash
docker compose run --rm translator          # batch metadata job: ./data/input, ./data/fields.txt → ./data/output
docker compose --profile api up -d          # the service, http://localhost:8000
curl -sf localhost:8000/health
curl -sf localhost:8000/ready
```

`PORT` moves the listener, the published port and the container's own `HEALTHCHECK` together:

```bash
PORT=9000 docker compose --profile api up -d
```

A clean stop of the service exits 143 (128 + SIGTERM), which Compose and Kubernetes report as non-zero; that is
the expected value.

## Call the HTTP service

The same pipeline behind `POST /translate`. Its start, request fields, responses, errors and limits are in
[service/README.md](../service/README.md); the contract is [service/openapi.json](../service/openapi.json).

```bash
curl --fail-with-body -sS -X POST localhost:8000/translate \
     -F "file=@data_samples/my_documents/C-TX-000000101.xml" -F "xpaths=<amcr-fields.example.txt" -F "is_alto=false" \
     -F "source_lang=cs" -F "output_mode=replace" -o C-TX-000000101_en.xml
```

`xpaths` is the field list, one XPath per line: `-F "xpaths=<FILE"` sends a file's content as the field. Without it
a metadata record is refused (422, `cause` `missing_xpaths`), and so is a list with an XPath that cannot be evaluated (422, `cause` `invalid_xpaths`; on the command line, exit 1), before anything is translated.

`output_mode=append` works the same way, but its AMČR output does not validate against AMČR 2.2 (above).
`is_alto`, `source_lang`, `target_lang`, `output_mode`, `response_format`, `fast_align`, `include_record`,
`include_log` and `xsd_strict` are accepted **either** as multipart form fields or as query-string parameters. A
boolean that cannot be read is refused (422) from either place, so `?is_alto=ture` is an error and not ALTO.

The service is stateless: per-request scratch lives in a temporary directory that ends with the request, so
replicas scale horizontally. It has no authentication or rate limiting. `/translate` does unbounded outbound work
against a translation backend for any caller, so deploy it behind your own gateway or on a trusted network, not
directly on the public internet.

## With a document record

Under record schema 2.0 the translator is not a stage of the document pipeline and writes nothing into the record:
the pilot's job is `metadata` → `metadata-en` with the field list AMČR sends. The record options stay: a record
given with `--document-json` names the outputs by its `doc_id` and is handed back with nothing added. Without one,
no record is written. For example, an ALTO page of a document whose record you have:

```bash
python main.py <doc>-1.alto.xml --alto --formats alto.xml --source_lang cs --target_lang en -o out \
    --document-json <doc>.document.json --document-json-out out/<doc>.document.json
```

The record comes in and goes out with nothing added. Its `doc_id` is **inherited**, never re-derived from the
page's file name, because the input is a page (`…-1.alto.xml`), not the document. The stages before and after,
and how the AMČR deployment chains them: the
[hub's workflow page](https://ufal.github.io/atrium-project/workflows/translator/).

## Call it from a coding agent

The `agent-skill` branch packages the HTTP service as an Agent Skill, so a coding agent can translate a file by
calling a running service. Its client sends no field list, so against this release's service it translates ALTO
pages only: a metadata record sent through it is refused (422, `cause` `missing_xpaths`). Installation and the
contract it relies on: [Agent skills](https://ufal.github.io/atrium-project/agent-skills/) on the hub.

## The command line and the service

Both entry points run one code path. It covers the mode decision (`utils.xml_kind`), the file naming
(`main.translated_filename`), `main.process_single_file` for the translation, the log and the record, and the
paradata's keys. `main.build_run_config` builds the run's parameters, and `main.run_outcome_config` what it counted:
protected vocabulary terms, LINDAT's degenerate replies and the XSD verdicts.

A scratch harness compared the two on 256 combinations, with one stub backend and language detector on both
sides. The combinations covered ALTO named `.alto.xml` and `.xml`, and an AMČR record; the mode detected and
named; `cs` and `auto`; `replace` and `append`; `--fast-align`; a vocabulary; a seed record; and no XSD, a passing
one, a failing one and a strict one. The XML, the log, the record and the paradata's keys and values were equal in
every case but the strict-XSD one in the table.
[tests/test_cli_service_parity.py](../tests/test_cli_service_parity.py) keeps the main cases.

| Input or setting     | Command line                                                                                       | Service                                                                                      | Same?                                                                                                                                   |
|----------------------|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| How much per run     | a file, a folder, a `.txt` list of URLs                                                            | one XML document per request                                                                 | differs: the service is stateless and fetches no URLs                                                                                   |
| ALTO or metadata     | the root element, unless `--alto`, `--xpaths` or `--formats`                                       | the root element, unless `is_alto`                                                           | the same                                                                                                                                |
| Source language      | `--source_lang`, config.txt `source_lang`, else `cs`                                               | `source_lang`, else `auto`                                                                   | the same when given; the defaults differ                                                                                                |
| Target language      | `--target_lang`, config.txt `target_lang`, else `en`                                               | `target_lang` (a form field or query parameter), else `en`                                   | the same default; both can be changed                                                                                                   |
| Fallback language    | `--default-source-lang`, config.txt, `DEFAULT_SOURCE_LANG`, `cs`                                   | `DEFAULT_SOURCE_LANG`, `cs`                                                                  | the same rule, set per deployment                                                                                                       |
| Output mode          | `--output-mode`, config.txt, `OUTPUT_MODE`, `replace`                                              | `output_mode`, `OUTPUT_MODE`, `replace`                                                      | the same; an unknown value: `--output-mode` refuses it, the service warns and uses `replace`                                            |
| `--fast-align`       | a flag                                                                                             | `fast_align=true`                                                                            | the same                                                                                                                                |
| XPath targets        | `--xpaths FILE`, per run; no default; a file that names no XPath is refused (exit 1)               | `xpaths`, per request; without it a metadata request is refused (422)                        | the same list, sent with each job                                                                                                       |
| Backend, vocabulary  | `--backend`, `--vocabulary` or config.txt                                                          | `TRANSLATION_BACKEND`, `VOCABULARY_PATH`                                                     | differs: set per deployment                                                                                                             |
| XSD validation       | `--xsd` (a URL or a path), `--xsd-strict`                                                          | `XSD_PATH` (a local file, loaded at startup), `xsd_strict`; the verdict in the answer        | the same verdict; the service never fetches a schema                                                                                    |
| A strict XSD failure | nothing is written for the document, which fails (exit 3) and is listed as skipped in the paradata | 422 `xsd_validation_failed`, no XML                                                          | the same: an invalid translation is not a result (D13)                                                                                  |
| The record           | handed back when `--document-json` was given, nothing added                                        | returned when `document_json` was sent, nothing added                                        | the same record                                                                                                                         |
| The log              | `<doc>_log.csv` beside the XML                                                                     | with `include_log=true`: `log_csv`, or a part of the multipart answer                        | the same rows                                                                                                                           |
| An invalid record    | a warning on stderr; the record is still handed back                                               | passed through; `document_json_schema_error` in the JSON answer (the multipart one has none) | the same record                                                                                                                         |
| Paradata             | a file in `<output>/paradata/`, program `translator`                                               | the `CreateAction` of the JSON and multipart answers, program `translator`; none in bare XML | the same program, keys and values (`tests/test_cli_service_parity.py`); settings only in `config`, files as entries by name and SHA-512 |

## Troubleshooting

| Symptom                                              | Cause                                                                                                                                                                                                                                  | Fix                                                                                                                                                  |
|------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------|
| `.env` values have no effect under `python main.py`  | `.env` is read by Compose (`env_file`) for the container; `main.py` reads only the process environment                                                                                                                                 | export the variables (`set -a; . ./.env; set +a`), or run through Compose                                                                            |
| `EACCES` writing to `./data` under Docker            | the host directory is not writable by uid 10001, the image's default user                                                                                                                                                              | run with `--user "$(id -u):0"`; under Compose set `ATRIUM_UID` in `.env`                                                                             |
| A metadata run finds nothing and exits 2             | a folder of records scanned with config.txt's `formats = alto.xml`, which picks up only `*.alto.xml`                                                                                                                                   | pass `--xpaths`, or `--formats xml` (`xml,txt` for a URL list)                                                                                       |
| The run exits 1 before translating                   | a refused language pair, a field list that names no file or holds no XPath, a missing vocabulary file, an XSD that cannot be loaded, or a backend that cannot start; the `[ERROR]` line names which                                    | fix what the line names                                                                                                                              |
| Container reports healthy, nothing can reach it      | `HOST=127.0.0.1` binds inside the container only                                                                                                                                                                                       | leave `HOST` unset (it defaults to `0.0.0.0`)                                                                                                        |
| `--source_lang auto` is refused (exit 1; 501)        | the FastText model could not be downloaded or loaded, so nothing can be detected (`dependency_missing`)                                                                                                                                | check `GET /health?deep=true`, which names the reason; or pass `--source_lang`, which skips detection                                                |
| `/translate` answers 422 for a metadata file         | no `xpaths` sent with the request (`cause: "missing_xpaths"`): the field list comes with each job                                                                                                                                      | send the list as `xpaths`, one XPath per line                                                                                                        |
| A translation run is slow, with no error             | page batches fell back to one request per item, after a line-count mismatch, an implausible reply or a transport error                                                                                                                 | read the per-document `WARNING` summary, which counts each cause                                                                                     |
| `LINDAT: N degenerate reply(ies) re-requested`       | the translation service answered some requests with a looping or empty reply; each was asked again                                                                                                                                     | nothing: the guard recovered them, at the cost of time. A reply it cannot recover fails the run (next row)                                           |
| The run fails with `limit_exceeded` (exit 3, or 422) | a segment stayed degenerate after the end-of-document re-run, or an ALTO line's translation could not anchor its words; an untranslated or misplaced line is not a result, so the job fails and the command line stops                 | run it again later; raise `LINDAT_GUARD_RETRIES` / `TRANSLATION_RERUN_ROUNDS` if it recurs; for ALTO, `--fast-align` accepts placement by word count |
| Rows marked `unsupported_lang` in `_log.csv`         | with `--source_lang auto`, FastText was confident the segment is a language the backend cannot translate (Latin, Hungarian on LINDAT); it was translated from the fallback language, as the paradata's `translations` parameter counts | review those rows; translate them with a backend that has the language (`ct2`), or pass `--source_lang`                                              |
| `XSD validation failed` on an `append` AMČR record   | AMČR 2.2 accepts neither `xml:lang` on the translated field nor its repeated sibling                                                                                                                                                   | expected for `append`; use `replace` where the record must validate                                                                                  |
| The TEATER harvest yields nothing, with an SSL error | `teater.aiscr.cz` serves an incomplete certificate chain                                                                                                                                                                               | point `REQUESTS_CA_BUNDLE` at a bundle with the missing intermediate ([above](#build-the-vocabulary))                                                |
| Container exits 143                                  | a clean SIGTERM drain                                                                                                                                                                                                                  | expected; not a failure                                                                                                                              |
