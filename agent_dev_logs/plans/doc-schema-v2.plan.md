# Strategy — [atrium-project#84](https://github.com/ufal/atrium-project/issues/84) (doc-schema-v2): the translator's metadata-en job

> _**Refreshed 2026-12-06 (evening)**: #76 merged; the record and paradata contract is unchanged; Status — 12-06._
> _**Refreshed 2026-12-06**: the synthetic ALTO page, its outputs and the ALTO option moved to the `research` branch (the research split); the three invented records and their metadata outputs stay._
>
> _**Refreshed 2026-11-30** (Status — 11-30: synthetic samples, the defaults, invalid XPaths refused, the paradata file names)._
>
> _**Refreshed 2026-11-29**: Status — 11-29 (the command line aligned with the service once more, #68; the skill branch, #69; in review)._
> _**Refreshed 2026-11-28**: Status — 11-28 (merged and released as `v2.0.0-beta`; the hub's lanes, the chain sample at the tags and `doc-schema-v2` next)._
> _**Refreshed 2026-11-27 (evening)**: Status — 11-27 (evening) (ARÚP's answers on atrium-project#84, comment 7; the PR adjusted)._
> _**Refreshed 2026-11-27**: Status — 11-27 (the non-A options of atrium-project#84 prepared, not pushed)._
> _**Refreshed 2026-11-25**: Status — 11-25 (the v2.0.0-beta release prep)._
> _**Refreshed 2026-11-22**: #65 merged (atrium-project#79 and #40: the docs, the CLI's refusal of a metadata run
> without a field list, the CI schedules); the pins at `fbffe25`._
> _**Refreshed 2026-11-19**: "Status — 11-19": #61–#64 on `test`; aiscr-webamcr#3570 and its criterion 3; the pairs of
> #4 and #52 removed._
> _**Refreshed 2026-11-14 (afternoon)**: "Status — round 6 (11-14)": the hub merged, the pins moved, round 6._
> _**Refreshed 2026-11-14**: "Status — PR (11-14)": the PR's checks and round 5's fixes._
> _**Refreshed 2026-11-13**: "Status — round 2" (the code, pushed 11-13 to `test`) and round 4's notes. The file keeps
> the name `doc-schema-v2.plan.md` (it was `84.plan.md` on 11-12 and 11-13)._
> _**Refreshed 2026-11-12** on ARÚP's output contract of 12 November (D34, D35, D36) and atrium-project#84 §5 (motyc,
> 11-12); code read at `55e178e` (= `test`). The change as a whole is the hub's:
> [plan](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md) ·
> [digest](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/digests/84.digest.md) ·
> contract digest.
> This file is this repository's slice only; the repository has no open issue. Its 11-11 version
> (written before the issue existed) is superseded; the section "2026-11-12" is the current reading._

**Status (2026-12-14)**: 🟡 **ARÚP's answer 7 of 13 December (atrium-project#84): the pipeline asks for JSON or multipart, the bare XML default stays; documented, the shared modules re-vendored (not pushed). The pins move after the hub merges.**

**Status (2026-12-06)**: 🟡 **#76 merged (`9e2de84`): metadata records only, so the synthetic ALTO page, the ALTO option, `ct2`, the bake-off and `eval/langid_report.py` named below are on the `research` branch. The record (handed back unchanged) and the paradata of `metadata-en` are unchanged. 2.1.0-beta is tagged once the split is approved.**

**Status (2026-11-30)**: 🟡 **Prepared for v2.0.1-beta (not pushed): three invented records and the synthetic ALTO page replace the real samples (atrium-project#16, outputs regenerated through LINDAT); the batch image starts with `--help`; an XPath that cannot be evaluated is refused; paradata file names that cannot collide. See "Status — 11-30".**

**Status (2026-11-29)**: 🟡 **After the release, the command line aligned with the service once more on record 2.0 and
paradata 3.0 (atrium-project#84, atrium-project#10): one program id (`translator`) on both sides; `--xsd-strict` fails
the document as the service's 422; `detected_kind` in `parameters`; the command line's `config` from the warm backend.
In review: #68 (`v2-beta-post` → `test`), then #69 (`agent-skill-v2-beta` → `agent-skill`); the `gh-pages` card
deployed. No release in this round (a v2.0.1-beta to be proposed after the merges); `doc-schema-v2` waits for motyc on
#84.**

**Status (2026-11-28)**: 🟢 **Released as `v2.0.0-beta` (`a2559aa`, 11-28): #67 squash-merged (`2a46b04`, atrium-project#84's decisions 1, 2) after the re-pin to the hub's `ff0a8ea` (`v1`), with both AMČR replace folders from the cluster (runner `7f01d78`, the tag's code); the release run is green and the images are certified. Next, in the hub: both E2E lanes on the `2.0.0-beta` images, and `doc-schema-v2`'s tag (motyc is asked on atrium-project#84). #61 was closed on 11-25. See the DEVLOG entry of 11-28.** _(superseded 11-29: the alignment after the release)_

**Status (2026-11-27, evening)**: 🟡 **ARÚP answered atrium-project#84 (comment 7). #67 is adjusted: `config` keeps the run's settings only; the vocabulary and a local XSD are input entries by name and SHA-512, beside the records (`metadata` in, `metadata-en` out) (decisions 1, 2); `vocabulary_sha512` leaves `config`; the command line names each `_log.csv` it writes as an output entry, the service none. The LINDAT sample is regenerated; the EuroLLM one is for the cluster. See the DEVLOG entry of 11-27 (evening).** _(superseded 11-28: merged and released)_

**Status (2026-11-27)**: 🟡 **The non-A options of atrium-project#84 prepared (not pushed; ARÚP has not answered): the paradata `config` names the input, output, vocabulary and a local XSD, never paths (decision 1), and fingerprints the vocabulary by `vocabulary_sha512` (decision 2), on the command line and the service; `/info` keeps its SHA-256. One PR, after the hub's. See the DEVLOG entry of 11-27.** _(superseded 11-27 evening: ARÚP answered)_

**Status (2026-11-22)**: 🟡 **As on 11-19, now pinned to `fbffe25` since atrium-project#79's merge (11-22, #65 `a064ac4`); `test` is one commit past `master`. The command line refuses a metadata run with a missing or empty field list (exit 1), as the service does (422 `missing_xpaths`). `lindat-daily.yml` and `scheduled-smoke.yml` run by dispatch only on `test`; on `master` until the release merge (atrium-project#77).** _(superseded 11-25: the release prep)_

**Status (2026-11-25)**: 🟢 **v2.0.0-beta release prep in #66 (`v2-beta-prep` → `test`), CI green; the ct2 EuroLLM path fixed for short fields, both AMČR replace folders this version's (checked 11-25). Tag 26 November after the merge.** _(superseded 11-28: tagged `v2.0.0-beta` on 11-28, after ARÚP's answers)_

**Status (2026-11-19)**: 🟡 **This repository's part is on `test` (#60, #62, #63), pinned to `02cbd01`; `master` =
`test` (`3b966c5`). Open on AMČR's side: aiscr-webamcr#3570 has no XPath list yet, and its acceptance criterion 3
still asks for a "translation licence" (D2, D34): a question for the meeting. The release (`v2.0.0-beta`) goes with
the batch (atrium-project#77).** _(superseded 11-25: the release prep)_

**Status (2026-11-14, afternoon)**: 🟡 **The hub's PR is merged and this repository is pinned to it: drift is green.
Round 6 completes this repository's part where no answer is pending; see "Status — round 6". The release (v2.0.0-beta)
is cut at K4TEL's cadence.** _(superseded 11-19: all on `test`)_

**Status (2026-11-14)**: 🟡 **[atrium-translator#60](https://github.com/ufal/atrium-translator/pull/60) is open
(`doc-schema-v2` into `test`); see "Status — PR". Drift clears once the hub's PR merges and the pins move; the
record-major check clears at this tool's next release, which raises its major version.** _(superseded 11-14 afternoon)_

**Status (2026-11-13)**: 🟡 **Implemented, pushed 11-13 to `test`; see "Status — round 2". Deferred items are listed there.** _(superseded 11-14: the PR is open)_

**Status (2026-11-12)**: 📋 **Planned, not started. The field list comes with each request; there is no default
list, and metadata mode refuses a request without one (D34). `amcr-fields.txt` stays only as a documented example
that nothing loads (K4TEL, 11-12; #84 §5 says the file goes — an example that is never read meets D34's "no default
list"). `metadata-en` runs on archiving, follows `metadata`'s protection in the Digital Archive (D36), and is not
published until atrium-project#78 is settled (D35).**

## 2026-11-12 — what the contract of 12 November changes here

| Point              | Today                                                                                                                         | Under D34                                                                                                                                              |
|--------------------|-------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------|
| Service field list | loaded once at startup from `AMCR_FIELDS_PATH` (default `amcr-fields.txt`, `service/api.py:332`; `_load_xpaths()` 425; 472)   | a form field of each metadata request (XPaths inline, not a URL); no startup load, no `AMCR_FIELDS_PATH`                                               |
| No list            | 422 "requires XPath targets, and none are configured" (`service/api.py:791-800`), reached only when the startup file is empty | the same 422 for a metadata request without the field; the message names the field                                                                     |
| CLI                | `--xpaths`, else config `fields = amcr-fields.txt` (`config.txt:34`; `main.py:563-564`)                                       | `--xpaths` required in metadata mode; the `fields =` key goes                                                                                          |
| `amcr-fields.txt`  | the default list; copied into the release's `dist/` (`.github/workflows/release.yml:161`)                                     | a documented example only (e.g. under `docs/examples/`), never loaded, not shipped as configuration; AMČR's list is authoritative (aiscr-webamcr#3570) |
| Paradata           | —                                                                                                                             | the list used (XPaths only) in `paradata/metadata-en` `parameters`; no field text, no per-field log                                                    |
| Publication        | —                                                                                                                             | `metadata-en` not published until #78 (D35); served under `metadata`'s protection (D36): AMČR's side                                                   |

Tests that pin the startup list (`tests/test_api.py`, `tests/test_cli_and_routing.py`, `tests/test_limits.py`,
`tests/openapi_contract_data.py`) and the docs that name the default (`README.md`, `service/README.md`,
`docs/configuration.md`, `docs/usage.md`, `docs/how-it-works.md`, `docs/development.md`, `docs/reference/cli.md`,
`docs/decisions/output-mode.md`, `CONTRIBUTING.md`, `data_samples/README.md`) move with the change; `eval/bakeoff.py`
and `eval/langid_report.py` pass the example explicitly.

**Samples** (atrium-project#16, motyc 11-12): the answer names keyword-extract and digital-convert, not this
repository; `data_samples/my_documents/` (15 AMČR records), their translations and
`eval/results/issue4_bakeoff_2610/` keep #20's status of 06-08 unless the next meeting decides otherwise (hub #16
plan, action 7).

Unchanged from 11-11: nothing in the record, D13 in the job, SHA-512 and distribution names, components as facts,
docs without ALTO or full-text translation in the pipeline (tasks 2–6 below).

**Status (2026-11-11)**: _(superseded 11-12 where the section above differs)_ 📋 **Planned, not started. The translator leaves the document chain: a separate
record-level job turns AMČR's `metadata` into `metadata-en` (variant E) and writes nothing into the record. Code
follows the hub's shared modules.**

## The job

- **Input:** AMČR's `metadata` (AMČR 2.2 XML) and the XPath list, which belongs to AMČR (aiscr-webamcr#3570) and
  travels with each job. `amcr-fields.txt` is an example only.
- **Output:** `metadata-en` in `replace` mode (the default, `utils.py:60`), keeping the AMČR 2.2 structure, so
  AMČR's existing protected-field filter applies unchanged. `metadata-en` follows exactly the access rules of
  `metadata`; that is AMČR's side.
- **Protected fields** (`chranene_udaje`) may go to LINDAT: a secure service (contract §5.7).
- **The job type** is added by aiscr-docs-pipeline#13.
- **In the record:** nothing. `translations` and `entities[].translation_en` are reserved (D19).
- **The per-field `_log.csv`** (`[doc_id, "", xpath, source, translation, status]`) is never stored. The service
  already discards it; the CLI writes it locally only (`main.py:681`).
- **A segment left untranslated** after the retries fails the job (D13): no partial `metadata-en`.

## Tasks (next rounds)

1. **The field list per job** _(11-12: per request, no default, refusal without one — the table above)_: the service takes the list inline with each request. Not a URL: the reason
   `service/api.py:337` gives for the XSD holds, since a URL from a request would make the service fetch. Today it
   loads the list once at startup from `AMCR_FIELDS_PATH` (`service/api.py:332`, `_load_xpaths()` at `:425`, `:472`);
   the CLI takes `--xpaths` (`main.py:453`) or config `fields =` (`main.py:563-564`).
2. **Nothing in the record in pipeline mode** (D1, D19): no `translations` block (`utils.py:976-990`,
   `:1876-1890`, with fields the schema does not declare), no `derived_from.translated_xml` (`main.py:778`).
3. **D13 in the job:** an untranslated segment fails it (today kept as source and noted `skipped`,
   `utils.py:809-817`). So does a UDPipe timeout that leaves a chunk's terms unprotected
   (`processors/lemmatizer.py:204-210`, `skipped`), once the hub's limits make `skipped` raise. Language sampling
   (`utils.py:411-417`) and segment splitting (`processors/chunking.py:68-72`) stay recorded.
4. **Paradata in the stored form** (§5.5): the action (`service/api.py:1127-1134`) names the upload and the
   translated XML by SHA-256 and adds record blocks. The job's action names `metadata` and `metadata-en` by
   distribution name and SHA-512, records the field list as a parameter, holds no field text and no record blocks.
5. **Components as facts** (D2): `para_config.txt` keeps its rows with their terms; no calculated licence (hub
   task 2). `docs/reference/paradata.md:79-89` shows an `effective_license`; it goes with the docs.
6. **Docs:** the README and user docs stop presenting full-text or ALTO translation as part of the pipeline
   (`README.md:98-103`, `docs/how-it-works.md:58-65`, `docs/usage.md:397-420`); ALTO mode stays a tool feature
   outside it. `amcr-fields.txt` is documented as an example (`README.md:44`, `:54`, `docs/usage.md:100`, `:116`,
   `docs/configuration.md:51`, `:69`, `docs/how-it-works.md:305`, `docs/development.md:36`).

## Paradata

One action per job in `paradata/metadata-en`, with no field text:

- **object:** `metadata` (distribution name, SHA-512);
- **result:** `metadata-en` (SHA-512);
- **parameters:** the field list (XPaths only), the backend, the vocabulary version;
- **limits:** `sampled`, `split`;
- **components**, facts with their terms: CUBBITT via LINDAT (LINDAT's terms: atrium-project#78, postponed to the
  next meeting), UDPipe (lemma matching for term protection), the AMČR/TEATER vocabulary, and FastText when the
  source language is `auto` (`main.py:617-618`). No run licence such as "a LINDAT run is CC BY-NC-SA 4.0" (D2).

## Status — round 2 (11-13)

Local branch from `test`, on the re-vendored shared modules (record 2.0, paradata 3.0,
`ContentLimitError`); delivered as an archive with the commands to run; pushed 11-13 (below). Nothing posted.

- **Task 1, field list per request (D34):** the service takes an inline `xpaths` form field, one XPath per line,
  required in metadata mode (`422 invalid_request` without it). The CLI requires `--xpaths FILE` in metadata mode.
  `AMCR_FIELDS_PATH`, the startup load and config `fields =` are gone. `amcr-fields.txt` is a documented example:
  out of the release bundle and `.env.example`, listed in `.dockerignore`.
- **Task 2, nothing in the record:** `document_json` is still accepted ("just in case"): validated, `doc_id`
  inherited, returned unchanged. No `translations`, no `derived_from`, no licence.
- **Task 3, D13:** a segment kept as source and a UDPipe timeout raise; the glossary caps are `sampled`;
  `main.py` lets `ContentLimitError` fail the file.
- **Task 4, paradata:** metadata mode names `metadata` (input) and `metadata-en` (output) by SHA-512, with the
  field list, backend, model and vocabulary version as parameters; no field text. Full-text and ALTO modes (research
  use) name `original` and store nothing.
- **Tasks 5, 6:** `effective_license` and the licence wording go; full-text and ALTO translation are not presented
  as pipeline work in the README and docs.
- **Tests:** 1160 passed, 4 skipped (offline lane, -m "not slow").
- **Pushed** to `test` (11-13). Round 4 re-vendors the addendum's shared files; the suite then passes (1160, offline
  lane).
- **[atrium-project#78](https://github.com/ufal/atrium-project/issues/78#issuecomment-6827422711)** (11-12): LINDAT's
  Terms of Use set aside for the pilot; whether D35 holds in the pilot is the hub's Q14. The docs keep D35 until it is
  answered.

## Status — PR (11-14)

[atrium-translator#60](https://github.com/ufal/atrium-translator/pull/60), head `7b3b853`. Failing checks: check-drift
(canonical), because the callers read the hub at `v1` (`4435ffb`) while the copies are v2; api-contract, because the
record schema went from 1.0 to 2.0 without a major version. The causes across all seven PRs:
[hub plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md),
"Status — PRs".

Round 5 (not pushed):

- `atrium_rocrate.py` and `tests/test_atrium_rocrate.py` re-vendored: a crate root that asserts no licence names
  `#no-licence-asserted` again (RO-Crate 1.2 requires a root licence; atrium-project#6, motyc 11-12). The hub's PR
  failed its RO-Crate check without it.

The suite passes (offline lane): 1162. After the hub's PR merges, `v1` moves to its merge commit and
`scripts/pin_hub_reusables.py --sha` pins this repository's callers to it: drift clears. The record-major check stays
red until the release, which raises the major version in `para_config.txt` (`v1.7.8-beta` now), `CITATION.cff` and
`service/openapi.json`'s `info.version`.

## Status — round 6 (11-14)

The hub's PR (atrium-project#86) merged; `v1` moved to it and K4TEL pinned this repository's callers: drift green. Round
6 (local, delivered as an archive):

- `atrium_document.py`, its schema and `tests/test_document_originators.py` re-vendored: rows may carry
  `lines[].unit: "block"` (rule 5, written by ocr-postprocess only), and `quality_summary.lines` counts them as
  `block_units`. `v2.0.0-beta` as the unreleased version: `para_config.txt`, `CITATION.cff`, `service/openapi.json`
  (re-exported) and a CONTRIBUTING.md row marked Unreleased; api-contract passes with it.
- `docs/usage.md`: its contents list linked the removed section "As one stage of the pipeline"; it now links
  "With a document record".

The suite passes: 1163 (offline lane). Next: the hub's second PR for #84 (the E2E lanes, rule 5's mark), then `v1` and
the pins again; then this PR. Hub:
[plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md),
"Status — round 6".

## Status — the meeting's follow-ups (11-16 night)

atrium-project#84 round 8 (comment 3's update): `forms` gone, decode verdicts apart, one line key, the services' JSON in the record's names. Paradata per distribution waits for the next meeting (Q23). Not pushed.

- Re-vendored shared modules only (the line key and its check, the `decode-verdict` scheme); `service/openapi.json` re-exported. The hub's last translator page went with subtask E.
- **Checked:** 1163 passed (fast lane, `pytest-env`).
- **Next:** the hub's PR first; then this repository's, with the pins moved to it.

## Status — 11-19: on `test`; AMČR's list and criterion 3

- **On `test`:** #62 (the template `amcr-fields.example.txt`, #61), #63 (round 8), #64 (dependabot:
  `requirements-ct2.txt`, `ctranslate2`, 11-19). The hub's side of #61 is atrium-project#90 (the Galaxy wrapper takes
  the list as a required input).
- **aiscr-webamcr#3570** (no comment since motyc's of 11-12): the XPath list "is part of this issue", owned by AMČR
  and sent with each job (D34), but not posted. Criterion 3 reads "the paradata give the SHA-512 of the source
  `metadata` and the translation licence"; motyc's comment reads it as the SHA-512 plus the components' terms. Under
  D2 the paradata state no translation licence: whether the criterion's text is changed is for the meeting.
- **D35 and the storage contract:** `metadata-en` from LINDAT is produced and checked in the pilot, not published
  until atrium-project#78; LINDAT's terms are needed before production.
- **Ronald's answers (11-17):** nothing for the metadata job.
- **The tag:** after the pilot run on the cluster.

## Status — 11-30: samples, defaults, XPaths, file names (v2.0.1-beta)

- **Samples (atrium-project#16):** the 15 real AMČR records, the anonymised ALTO page, the append and ct2 folders and
  the per-record bake-off table are removed. `data_samples/my_documents/` holds three invented records (an OAI
  `dokument`, a bare `akce`, an OAI `lokalita`; valid against AMČR 2.2) and `sample.alto.xml` (the test fixture);
  `in-place_translated_files/` is regenerated from them through LINDAT (replace mode, `XSD: 3/3`), with its paradata.
  README, `config.txt`, `service/README.md`, the docs and `eval/langid_report.py` follow; `tests/test_limits.py` and
  `tests/test_degeneration.py` read the new samples.
- **Defaults:** the image's default command is `--help` (it was an ALTO run); Compose names the metadata run
  (`--xpaths`, `--formats xml`, `--output-mode replace`).
- **XPaths:** `utils.invalid_xpaths()` compiles and evaluates each XPath on a probe element; the command line refuses
  a list with an invalid one (exit 2) and the service answers 422 `invalid_xpaths`; an XPath that fails while a record
  is read stops that record with a named error. `tests/test_xpath_check.py`, `tests/test_cli_exit_codes.py`,
  `tests/test_api.py`.
- `atrium_paradata.py`: byte-identical to the hub's canonical module with `ParadataLogger.file_stem`; two runs in one
  second wrote one paradata file before. The hub-ref pin moves after the hub's PR merges.

## Status — 12-17: the backend chosen later; the re-vendor

- **atrium-project#77 (motyc, 12-17):** when metadata translation joins the pilot, ARÚP chooses between the `ct2`
  backend and LINDAT, whose terms are open in atrium-project#78. The README says so.
- **Re-vendored:** `atrium_assemble.py` and its test (aiscr-docs-pipeline#13), with the `ruff.toml` lines;
  `docs/development.md`'s tree lists it with `atrium_page_selection.py` and `container_entrypoint.py`.

## Depends on

_(11-19: the hub tasks are on `test`; still open: aiscr-webamcr#3570's list, atrium-project#78.)_

- Hub tasks 1 (the grants: `translations` reserved), 2 (no licence block), 3 (`file_entity` with SHA-512 and the
  distribution name), 4 (`skipped` raises); then re-vendoring.
- aiscr-docs-pipeline#13 (the job type; the distribution names come with the job); aiscr-webamcr#3570 (the XPath
  list); atrium-project#78 (LINDAT's terms).
- Hub task 7: the hub's E2E smoke runs this tool on an ALTO page with a record (`docs/usage.md:397-420`); the lanes
  move to the new order there.
- None of Q1–Q7 is the translator's. The meeting digest already answers whether the service takes the field list
  per request (not today).

## Superseded in this repository's logs

All in closed issues' files (listed, not edited; the pairs of #4 and #52 removed 11-19, the issues keep the history):

- `plans/46.plan.md:25`, `:32`, `digests/46.digest.md:32`, `:55`: `amcr-fields.txt` as the list → AMČR's list, sent
  with each job.
- `digests/46.digest.md:63`, `digests/4.digest.md:125`: a licence per run or backend → components with their
  terms (D2).
- `digests/52.digest.md:23`, `digests/46.digest.md:62`: `translations.*` record fields → nothing in the record
  (D19).
- `digests/46.digest.md:60`, `digests/52.digest.md:91`: a segment kept as source with a `skipped` note → the job
  fails (D13); likewise option (b) in `digests/52.digest.md:37`, `:56`, `plans/52.plan.md:19`, `:32`.
- `plans/46.plan.md:29`: acceptance reads the `_log.csv` statuses → the CSV is never stored; the job's outcome
  and its paradata.

## Not in scope

- Full-text and ALTO translation in the pipeline: a later decision.
- AMČR's access rules for `metadata-en`, its protected-field filter and the record's RO-Crate (AMČR's side).
- CI schedules: `lindat-daily.yml` and `scheduled-smoke.yml` go with atrium-project#81 (CI on pull requests and
  releases only, security updates excepted); `codeql.yml` and `security.yml` keep theirs. Done on `test` with #65
  (11-22).
- Galaxy work beyond the 30 September agreement: parked. The 11-06 entry moved the hub's Galaxy wrapper pin
  (`DEVLOG.md:919`); no action.
