# Outputs

For users and reviewers who read what a run produced. It answers which files a run writes, what each column and
`status` of the translation log means, and what the run records about each document. The paradata is in
[paradata.md](paradata.md). The service returns the same document and provenance in its response instead of writing
files, and the same record and log when the request sends a record or asks for them (`document_json`, `include_log`;
[service/README.md](../../service/README.md#response)).

| Output              | Name                                                                     | Contents                                                                                         |
|---------------------|--------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------|
| Translated document | `<stem>_<target_lang><suffix>`, e.g. `sample_en.alto.xml`                | the same document, the same tags and coordinates; the text translated or the translation added   |
| Translation log     | `<file>_log.csv`                                                         | one row per ALTO line or metadata field ([below](#translation-logs))                             |
| Document record     | `<doc_id>.document.json`, or `--document-json-out`                       | only when `--document-json` gave one: that record, nothing added ([below](#the-document-record)) |
| Paradata            | `paradata/YYMMDD-HHmmss-<8 hex>_translator.json` in the output directory | the run's provenance ([paradata.md](paradata.md))                                                |
| RO-Crate            | `ro-crate-metadata.json`                                                 | only from `atrium_rocrate.py`'s own CLI, run over finished records                               |

The sample outputs in [data_samples/](../../data_samples/README.md) show the translated documents and logs of a
`replace` run, for invented AMČR-shaped records and a synthetic ALTO page. Each folder carries its run's paradata,
which name the version it was made with; neither carries a record, since a run writes one only when `--document-json`
gives it.

## Translation logs

A **per-document** CSV for every processed XML file, named `<original_filename>_log.csv` (for example
[C-TX-000000101_log.csv](../../data_samples/in-place_translated_files/xml/C-TX-000000101_log.csv)), written to
the output directory beside the translated XML, for line-by-line review.

| Column               | ALTO value                                            | Metadata value              |
|----------------------|-------------------------------------------------------|-----------------------------|
| `file`               | the source file name (stem)                           | the source file name (stem) |
| `page_num`           | the page index (1-based)                              | empty                       |
| `line_num`           | the `TextLine` element id                             | the full XPath              |
| `text_<source_lang>` | the original `CONTENT` text of the line               | the original element text   |
| `text_<target_lang>` | the translated text **as redistributed to that line** | the translated text         |
| `status`             | how the line's translation was obtained (below)       | the same                    |

| `status`           | Meaning                                                                                                                                                                                                                    |
|--------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `ok`               | Translated and aligned normally.                                                                                                                                                                                           |
| `rerun`            | Flagged during processing (a degenerate reply) and recovered by the end-of-document re-run.                                                                                                                                |
| `approx_alignment` | ALTO with `--fast-align` only: its block came back with fewer words than lines, so the line's words were placed by source word count. Without `--fast-align` such a line fails the job (D13).                              |
| `untranslated`     | Still degenerate after the re-run (ALTO: also a line that needed its own line translation and had no usable one). The run then fails, so a finished run has no such row; the committed samples, made before that rule, do. |
| `unsupported_lang` | `--source_lang auto` only: the segment was identified as a language the backend cannot translate, and was translated from the fallback language; review it. `untranslated` outranks it; it outranks the rest.              |

**ALTO.** The target column holds the tokens *aligned and redistributed* to each physical line, not a separate
translation of the line, so it shows exactly what was written into that line's `String` elements (or their
`ALTERNATIVE`s in `append` mode): the log is a faithful record of the reconstruction.

**Written once per document, in document order.** The log is written to `<doc>_log.csv.partial` and moved into
place when the document is done, so the previous log stays readable, and consistent with the previous XML, for the
whole run, and a failed or interrupted run never leaves an empty log.

The two text columns are named after the run's language codes: `text_cs` / `text_en` with `--source_lang cs`,
`text_auto` / `text_en` with `--source_lang auto`.

A metadata row looks like this (an invented record, for illustration; the real logs of the 15 sample records are in
[data_samples/in-place_translated_files/xml/](../../data_samples/in-place_translated_files/xml/)):

```text
file,page_num,line_num,text_cs,text_en,status
C-TX-000000000,,//amcr:amcr/amcr:dokument/amcr:popis,"Záchranný výzkum při stavbě rodinného domu.","Rescue excavation during the construction of a family house.",ok
C-TX-000000000,,//amcr:amcr/amcr:dokument/amcr:poznamka,"Nálezy uloženy v muzeu.","Finds deposited in the museum.",rerun
```

The second row is a field whose first reply was degenerate and whose re-run succeeded.

## The document record

Under record schema 2.0 the translator writes nothing into the document record. A record given with the input (`--document-json`, or `document_json` of
`/translate`) is read for its `doc_id` and handed back with nothing added, as a 2.0 record (a seed gains
`schema_version` and `record_type`; a 1.x record is migrated). Without one, no record is written. What used to be
the record's `translations` block is now the run's paradata, per document (`parameters.translations.<doc_id>`):

```json
"translations": {
  "CTX000000003": {
    "source_lang": "auto",
    "target_lang": "en",
    "backend": "lindat",
    "output_mode": "replace",
    "detected_source_lang": "cs",
    "unsupported_source_langs": {"la": 1, "hu": 1}
  }
}
```

`detected_source_lang` appears only when detection ran, and `unsupported_source_langs` only when an `auto` run met a
language it identified with confidence but could not translate (those segments were translated from the fallback
language, and their log rows say `unsupported_lang`). `output_mode` is there because a consumer that finds English in
a field needs to know whether the Czech was kept beside it or overwritten. No field text is recorded.

**`entities[].translation_en` is reserved:** the schema assigns it to the translator, but `entities[]` is written by
nlp-enrich, and the translator writes nothing into the record. It stays reserved: the AMČR pilot needs English only
for free-text metadata, so nothing asks for English entity names.

**The `doc_id` is inherited** from the baseline (`--document-json`) and never re-derived from the input's file name,
because the input can be a page (`<doc>-1.alto.xml`), not the document. The record, the log's `file`
column, the default record file name and the paradata key all take the document's id; the translated file and the
log keep the per-file name. A standalone run derives the id from the file name.
