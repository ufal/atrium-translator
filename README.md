# ATRIUM translator: AMČR metadata records translated into English in place

The translator translates the text inside an XML document and writes it back into the same document: every tag,
namespace and attribute stays. In the AMČR pilot it turns the free-text fields of an AMČR metadata record into
English, the fields named by a list AMČR sends with each job. It also translates ALTO pages (the OCR text of scanned
documents), keeping every word box's coordinates, for research and batch use; that is not part of the pipeline. Use
it when the result must stay the same document in another language. It reads XML only, not plain text or PDF.

[Releases](https://github.com/ufal/atrium-translator/releases) · [MIT licence](LICENSE) ·
[ATRIUM documentation](https://ufal.github.io/atrium-project/workflows/translator/) ·
[SSH Open Marketplace](https://marketplace.sshopencloud.eu/tool-or-service/CizIUW) ("Translator of XML files - ATRIUM")

## Inputs and outputs

| Input                                                                                        | Output                                                                                                  |
|----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| any XML but ALTO, with a list of XPaths (`--xpaths`): AMČR records, OAI-PMH responses, TEI   | the same documents, the named fields translated, or followed by an `xml:lang`-marked translated sibling |
| for research and batch use: ALTO XML pages (an `<alto>` root, or `--alto`)                   | the same pages, each word box's text translated, or given an `<ALTERNATIVE>` with the translation       |
| a file, a folder, or a `.txt` list of URLs (such as OAI-PMH `GetRecord` requests)            | per document, `<name>_log.csv`: the source and the translation side by side, with a `status` each       |
| optionally, an ATRIUM document record, and a vocabulary of Czech–English terms               | per document, the record handed back with nothing added; per run, the paradata                          |

Metadata mode translates the fields that a list of XPaths names, in AMČR records (bare or inside OAI-PMH envelopes) or
in any other XML. The pilot use is Czech to English: the free-text fields of AMČR metadata records, translated in
`replace` mode and checked against the AMČR 2.2 schema. The field list comes with each job (`--xpaths`, or the
service's `xpaths` field): AMČR passes its own list ([aiscr-webamcr#3570](https://github.com/ARUP-CAS/aiscr-webamcr/issues/3570)),
and [`amcr-fields.example.txt`](amcr-fields.example.txt) is a template example of one, not that list. A metadata run
without a list, or with one that holds no XPath, is refused before anything is translated. ALTO mode, which
translates the full text of OCR pages, stays for research and batch use; it is not part of the pipeline. The target
language is English by default; any other language the backend offers can be chosen.

Two output modes: `replace`, the default, overwrites the source text; `append` keeps it and adds the translation
beside it. Under the hub's [document contract](https://ufal.github.io/atrium-project/ecosystem/document-contract/)
(record schema 2.0) the translator writes nothing into the document record: a record sent with a file is handed
back unchanged. Every file a run writes:
[docs/reference/outputs.md](docs/reference/outputs.md).

## Quick start

**What you need:** Python 3.11 and a checkout, or Docker. Network access to LINDAT (`lindat.mff.cuni.cz`: the
translation service, and UDPipe when a vocabulary is loaded) and, when `--xsd` names AMČR's schema as below, to
`api.aiscr.cz`. With `--source_lang auto`, the language-identification model: the images carry it, and a checkout
downloads it once from Hugging Face. No GPU: the translation is done by a remote service, or by a server you run.

Translate the three invented AMČR-shaped records in `data_samples/my_documents` (no real AMČR record is shipped), from a checkout. The template field list stands in for
the list AMČR sends with each job:

```bash
git clone https://github.com/ufal/atrium-translator.git && cd atrium-translator
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python main.py data_samples/my_documents --xpaths amcr-fields.example.txt --formats xml \
    --source_lang cs --target_lang en --output-mode replace \
    --xsd https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd -o out
```

The same run with the published batch image, which carries the records but no field list: mount the job's list.

```bash
mkdir -p out
docker run --rm --user "$(id -u):0" -v "$PWD/out:/data/output" \
    -v "$PWD/amcr-fields.example.txt:/data/fields.txt:ro" ghcr.io/ufal/atrium-translator:<version> \
    data_samples/my_documents --xpaths /data/fields.txt --formats xml \
    --source_lang cs --target_lang en --output-mode replace \
    --xsd https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd -o /data/output    # <version>: 2.0.1-beta or later, without its v
```

Expected: exit code 0, and the log ends with `XSD: 3/3 record(s) valid.` For each record, `out/` holds
`<doc>_en.xml` with the free-text fields in English, and `<doc>_log.csv`, one row per translated field. A row looks
like this (an invented record, for illustration):

```text
file,page_num,line_num,text_cs,text_en,status
C-TX-000000000,,//amcr:amcr/amcr:dokument/amcr:popis,"Záchranný výzkum při stavbě rodinného domu.","Rescue excavation during the construction of a family house.",ok
```

`out/paradata/` holds the run's paradata. The ALTO page in the same folder is skipped, because this is a metadata
run. [data_samples/in-place_translated_files/xml/](data_samples/in-place_translated_files/xml/) holds the output of
the same run, with its paradata in `paradata/`
([data_samples/README.md](data_samples/README.md)). Releases before 2.0.0-beta are described by the README at their
tag.

**What the run calls.** LINDAT's translation service, and its UDPipe service too, because the shipped
[config.txt](config.txt) names the bundled vocabulary (terms are matched by lemma); the service loads no vocabulary
unless `VOCABULARY_PATH` is set. `api.aiscr.cz` for the schema. Without LINDAT, each request is retried
(`LINDAT_MAX_RETRIES`, 4 by default), then the document fails, the batch goes on, and the run exits 3. A UDPipe
request that times out fails the run; one that is refused or answers an error fails its document in the same way,
since the terms of its passage would go unprotected. Without the schema, the run stops before translating anything,
with exit code 1.

**As a service**, the `ghcr.io/ufal/atrium-translator-api` image answers `POST /translate` with the translated
document. A metadata record needs the field list in the `xpaths` field (`-F "xpaths=<amcr-fields.example.txt"`),
else the answer is 422 with `cause` `missing_xpaths`. It reads the same inputs the same way: the root element
decides ALTO or metadata unless `is_alto` is sent, and on request it returns the record sent (`document_json`), the
log (`include_log`) and an XSD verdict (`XSD_PATH`). What stays different, and why:
[docs/usage.md](docs/usage.md#the-command-line-and-the-service). Its start, endpoints and errors are in
[service/README.md](service/README.md).

## How it works

The default backend is the [LINDAT translation service](https://lindat.mff.cuni.cz/services/translation/) (CUBBITT).
Two alternatives can be selected: a language model behind an OpenAI-compatible API (the recommended self-hosted one is
Qwen3.8-27B) and, where no service can be reached, a CTranslate2 model run inside the translator (`ct2`; the `ct2`
image, built locally: [how](docs/translation-backends.md#a-model-run-locally-ct2)). Each document is translated in
pieces: an ALTO text block, or a metadata field. Unless the source language is given, FastText identifies it per
piece, and a guess is used only when it is confident and names a language the
backend can translate. Long texts are split at sentence boundaries. When a vocabulary is loaded, its terms keep
their agreed English: the LINDAT backend masks them before translation and restores them afterwards; the language
models get them as a glossary. Every reply is checked against its source. A reply that is empty, runaway, cut
short or looping is requested again and re-run at the end of the document. If it never recovers, the document
fails: no translation with a field left in the source language is returned. An ALTO block is translated whole for fluency and line by line as a ruler; the
fluent translation is then divided among the original lines and word boxes. Details:
[docs/how-it-works.md](docs/how-it-works.md).

## Where it fits in ATRIUM

In the AMČR pilot the translator is a record-level job, run on archiving: it turns an AMČR record's `metadata`
distribution into `metadata-en`, with the field list AMČR sends. It is not a step of the document pipeline, and it
writes nothing into the document record. Until the terms of LINDAT's services are settled
([atrium-project#78](https://github.com/ufal/atrium-project/issues/78)), AMČR does not publish outputs made through
them: the linguistic layer, the entities, the TEITOK file and the English metadata. The whole workflow: the
[hub's workflow page](https://ufal.github.io/atrium-project/workflows/translator/).

## Limits and maturity

- **A language pair the backend cannot translate is refused.** Nothing is translated first: the command line exits 1,
  and the service answers 422 with `cause` `unsupported_language_pair`. Into English, LINDAT translates from Czech, German, French,
  Polish, Russian and Ukrainian ([how a pair is checked](docs/how-it-works.md#the-three-backends)).
- **LINDAT is a public research service without a service-level agreement.** One of its replicas once answered every
  other request with a loop. The output guard recovers such replies at the cost of time, and a manual check probes the
  endpoint ([what was found](docs/evaluation/lindat-replies.md)).
- **`append` output is not valid AMČR 2.2.** The schema allows neither `xml:lang` on the free-text fields nor a second
  copy of them. Where a record must validate, use `replace`, the default. ALTO output is valid ALTO 3.1 in either mode
  ([the decision](docs/decisions/output-mode.md)).
- **Word positions in translated ALTO are approximate.** Line boundaries are exact; how a line's words are spread over
  its word boxes is constructed ([how the words are placed](docs/how-it-works.md#alto-dual-pass-reconstruction)). A
  line that cannot be placed exactly fails the file, unless `--fast-align` asks for placement by word count.
- **`ct2` on a GPU needs CUDA 12's cuBLAS** (12.8 or newer on a Blackwell card). EuroLLM on `ct2` drops short segments,
  and the published images do not include the `ct2` dependencies
  ([what was measured](docs/evaluation/backends.md#the-result-2026-10-19)).
- **Translation quality is not measured against references.** The backend comparison is reference-less and small, and no human has scored the translations yet ([the bake-off](docs/evaluation/backends.md)). The tests
  check behaviour, not translation quality.
- **The service has no authentication or rate limiting.** Deploy it behind a gateway or on a trusted network
  ([known limits](service/README.md#known-limits)).

More: the service's [Known limits](service/README.md#known-limits).

## On the `research` branch

What left this tool's releases in 2.1.0-beta is on the
[`research` branch](https://github.com/ufal/atrium-translator/tree/research), which has no CI, images or releases
([CONTRIBUTING](CONTRIBUTING.md#the-research-branch) says how it is kept in step). None of it is a pipeline step.

- **ALTO translation** with its dual-pass reconstruction: `--alto`, `--fast-align` and the service's `is_alto` and
  `fast_align`, in [`utils.py`](https://github.com/ufal/atrium-translator/blob/research/utils.py) and [`main.py`](https://github.com/ufal/atrium-translator/blob/research/main.py); the
  [sample page](https://github.com/ufal/atrium-translator/blob/research/data_samples/my_documents/sample.alto.xml), its [translation](https://github.com/ufal/atrium-translator/tree/research/data_samples/in-place_translated_files/alto)
  and `tests/test_alignment.py`.
- **An older `ct2` sample run** (EuroLLM, [`ct2_translated_files/`](https://github.com/ufal/atrium-translator/tree/research/data_samples/ct2_translated_files/xml)).
  The `ct2` backend itself is back in the tool (atrium-project#77, 13 December), with a run of Opus-MT cs→en in
  [`data_samples/ct2_translated_files/`](data_samples/ct2_translated_files/xml).
- **The backend bake-off** (#4): [`eval/bakeoff.py`](https://github.com/ufal/atrium-translator/blob/research/eval/bakeoff.py), its
  [results](https://github.com/ufal/atrium-translator/tree/research/eval/results/issue4_bakeoff_2610) and the [evaluation page](https://github.com/ufal/atrium-translator/blob/research/docs/evaluation/backends.md);
  [`eval/langid_report.py`](https://github.com/ufal/atrium-translator/blob/research/eval/langid_report.py), a per-block language report on ALTO pages.

## Documentation

| For                 | To                                                          | Read                                                                                                                                                   |
|---------------------|-------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------|
| using it            | try it on the sample records                                | [Quick start](#quick-start)                                                                                                                            |
|                     | set it up, translate ALTO and metadata, choose a mode       | [docs/usage.md](docs/usage.md)                                                                                                                         |
|                     | look up the command line, outputs, paradata, the vocabulary | [cli](docs/reference/cli.md), [outputs](docs/reference/outputs.md), [paradata](docs/reference/paradata.md), [vocabulary](docs/reference/vocabulary.md) |
|                     | set every option: config.txt and the environment            | [docs/configuration.md](docs/configuration.md)                                                                                                         |
| running the service | deploy and operate it, its errors and limits                | [service/README.md](service/README.md)                                                                                                                 |
|                     | see the API contract                                        | [service/openapi.json](service/openapi.json)                                                                                                           |
| judging the results | see the limits before relying on the output                 | [Limits and maturity](#limits-and-maturity)                                                                                                            |
|                     | see what was measured: the backends, LINDAT's replies       | [backends](docs/evaluation/backends.md), [LINDAT's replies](docs/evaluation/lindat-replies.md)                                                         |
|                     | see the components of a run and their licences              | [docs/reference/licences.md](docs/reference/licences.md)                                                                                               |
| changing the code   | understand languages, the guard, the ALTO reconstruction    | [docs/how-it-works.md](docs/how-it-works.md)                                                                                                           |
|                     | read why it is built this way                               | [backend choice](docs/decisions/backend-choice.md), [replace or append](docs/decisions/output-mode.md), [history](docs/decisions/history.md)           |
|                     | contribute, test, release; the release history              | [docs/development.md](docs/development.md), [CONTRIBUTING.md](CONTRIBUTING.md)                                                                         |

Terms used across the tools are explained in the [ATRIUM glossary](https://ufal.github.io/atrium-project/glossary/).
The documentation follows the ATRIUM
[documentation style](https://github.com/ufal/atrium-project/blob/main/docs/documentation-style.md).

## Licence, citation and acknowledgements

The code is MIT ([LICENSE](LICENSE)). Each run records the components it used, each with its own licence or
terms. The LINDAT translation and UDPipe services are offered under the
[LINDAT Terms of Use](https://lindat.mff.cuni.cz/en/terms-of-use), and their CUBBITT and UDPipe models are
CC BY-NC-SA 4.0. The [FastText language-identification model](https://huggingface.co/facebook/fasttext-language-identification)
is CC BY-NC 4.0 and is used only when the source language is detected. The AMČR and TEATER vocabularies are CC0. A
self-hosted model has its own licence; Qwen3.8-27B, for example, is Apache-2.0, and with `ct2` the CTranslate2 engine
(MIT) and the model family (EuroLLM and MADLAD-400 Apache-2.0, Opus-MT CC BY 4.0, NLLB-200 CC BY-NC 4.0) are listed. No licence of an output is
computed: the rights in an output follow the source document (the hub's
[Licences and paradata](https://ufal.github.io/atrium-project/ecosystem/licences/)).
The components, when each is used, and the inventory in [para_config.txt](para_config.txt):
[docs/reference/licences.md](docs/reference/licences.md). Cite with [CITATION.cff](CITATION.cff), which GitHub shows as
"Cite this repository".

Developed by [ÚFAL](https://ufal.mff.cuni.cz/), Charles University, with AMČR (the Archaeological Map of the Czech
Republic) as the pipeline partner. Funded by the European Union under Horizon Europe
([ATRIUM](https://atrium-research.eu/), GA 101132163), with the support of the LINDAT/CLARIAH-CZ (LM2023062) and AIS
CR (LM2023031) research infrastructures, funded by the Ministry of Education, Youth and Sports of the Czech Republic.
It translates with the
[LINDAT translation service](https://lindat.mff.cuni.cz/services/translation/), lemmatises with
[UDPipe](https://lindat.mff.cuni.cz/services/udpipe/), and builds its vocabulary from the
[AMČR OAI-PMH API](https://api.aiscr.cz/2.2/oai?verb=ListRecords&metadataPrefix=oai_amcr&set=heslo) and
[TEATER](https://teater.aiscr.cz/). © 2026 ÚFAL and ATRIUM. Contact: the
[issue tracker](https://github.com/ufal/atrium-translator/issues), or lutsai@ufal.mff.cuni.cz.
