## Sample inputs and outputs

> Every sample here is invented: no AMČR record or document is shipped
> ([atrium-project#16](https://github.com/ufal/atrium-project/issues/16),
> [#20](https://github.com/ufal/atrium-project/issues/20)). The records have the shape of AMČR 2.2 metadata and
> validate against its schema, but describe no real document, event or place. The 15 AMČR records and their
> translations that this folder held until `v2.0.0-beta` stay in git history only.

```
data_samples/
├── my_documents/                     inputs
│   ├── C-TX-000000101.xml            an invented document record, in an OAI-PMH envelope
│   ├── C-000000102A.xml              an invented fieldwork event, a bare <amcr:amcr> record
│   ├── C-L000000103.xml              an invented site, in an OAI-PMH envelope
│   └── sample.alto.xml               a synthetic two-line ALTO page (the test fixture of tests/fixtures/)
├── vocabulary.csv                    the glossary (keyword-extract's curated list, see below)
└── in-place_translated_files/        --output-mode replace (the default), made with this version
    ├── xml/                          the three records: <doc>_en.xml, <doc>_log.csv, paradata/
    └── alto/                         the ALTO page (research use, not a pipeline step): sample_en.alto.xml, sample_log.csv, paradata/
```

| Folder                           | Backend                   | `--source_lang` | `--xsd`  | Result                              |
|----------------------------------|---------------------------|-----------------|----------|-------------------------------------|
| `in-place_translated_files/xml`  | `lindat` (LINDAT CUBBITT) | `cs`            | AMČR 2.2 | `XSD: 3/3 record(s) valid.`         |
| `in-place_translated_files/alto` | `lindat`                  | `cs`            | —        | both lines translated, boxes kept   |

**The `xml` folder has the shape of AMČR's production job**: LINDAT, `replace`, `--source_lang cs`, the curated
vocabulary, validated against AMČR 2.2, and the field list of [amcr-fields.example.txt](../amcr-fields.example.txt),
an example: AMČR sends its own list with each job. Its paradata record the field list (`parameters.xpaths`) and the
vocabulary terms protected; each field's `status` is in the document's `_log.csv`. ALTO translation is research and
batch use, not a step of the AMČR pipeline, whose job is the record-level `metadata` → `metadata-en` translation.

Each folder holds, per input document:

| File                                 | Content                                                                                                                     |
|--------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|
| `<doc>_en.alto.xml` / `<doc>_en.xml` | the translated document                                                                                                     |
| `<doc>_log.csv`                      | QA log: `file, page_num, line_num, text_<src>, text_en, status` — one row per ALTO line / metadata field, in document order |

`status` in the log is `ok`, `rerun` (the backend's reply was degenerate and the end-of-document re-run
recovered it), `approx_alignment` (ALTO: the line's anchor was unusable, so its words were placed by word count)
or `untranslated` (still degenerate after the re-run — the source text was kept, the target cell is empty); with
`--source_lang auto` also `unsupported_lang` (identified with confidence as a language the backend cannot translate,
and translated from the fallback language; translator#52).

The two output modes, for reference (only `replace` is shipped):

* **replace, ALTO** — every `String/@CONTENT` holds the English words aligned to that box; an existing block
  `LANG` is moved to `en`.
* **append, ALTO** — every `CONTENT` is the source text, untouched; the English for that box is in
  `<ALTERNATIVE PURPOSE="translation:en">` inside the `String`.
* **replace, AMČR** — the targeted field's text is English; the records stay valid against AMČR 2.2 (3/3).
* **append, AMČR** — the source field is kept (and gets `xml:lang="cs"`), followed by a sibling with the same tag
  and `xml:lang="en"`; AMČR 2.2 rejects that (0/3: `xml:lang` is not declared on the free-text fields and the
  repeated element is not allowed there).

### Licences

The invented records and the synthetic ALTO page are under [LICENSE](LICENSE) (CC BY-NC 4.0), as the other files
here. Their translations were made by LINDAT's translation service, whose outputs are CC BY-NC-SA 4.0. A LINDAT run
lists LINDAT and the UDPipe models (CC BY-NC-SA 4.0) as components in its paradata.

> The AMČR/TEATER vocabulary is **CC0**, as its rights holder AMČR stated
> ([atrium-project#6](https://github.com/ufal/atrium-project/issues/6#issuecomment-5867861653), 2026-09-28).
> **`vocabulary.csv`** is **CC0** per that statement. Since 2026-10-18 it is built from atrium-keyword-extract's
> `v1.3.0-beta` vocabulary (`python load_vocab.py --from-release v1.3.0-beta`): the 4,715 pairs of its curated list,
> each with the identity of the concept that won it and, for 1,961 of them, the concept's description (cut to 500
> characters).

### Regenerating them

Run from the repository root, **one command at a time** — concurrent runs against the public LINDAT endpoint
coincided with the degenerate replies that motivated the guard — and commit a folder only after its run has printed
`PROCESSING COMPLETE`: each document's log and XML are replaced only when that document is finished. Each run writes
its paradata into the folder's `paradata/`; commit them with the folder, as the run wrote them (the whitespace hooks
leave the sample folders alone, so the SHA-512s in the paradata still match; keep the logs' line ends, as the run
wrote them, for the same reason). The paradata `config` holds the run's settings; the records are its `metadata`
inputs and `metadata-en` outputs, and the vocabulary, the field list, a local XSD and each `_log.csv` are entries by
file name and SHA-512, never by the path the command line was given (atrium-project#84).

```bash
# AMČR-shaped metadata, LINDAT, replace: the production shape
python main.py data_samples/my_documents --xpaths amcr-fields.example.txt --formats xml \
    --source_lang cs --target_lang en --output-mode replace \
    --xsd https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd \
    -o data_samples/in-place_translated_files/xml
```

```bash
# The ALTO page (research use)
python main.py data_samples/my_documents --alto --formats alto.xml \
    --source_lang cs --target_lang en --output-mode replace \
    -o data_samples/in-place_translated_files/alto
```

The shipped [config.txt](../config.txt) names `vocabulary.csv`, so both runs protect its terms (matched by lemma
through LINDAT's UDPipe).
