# 📓 atrium-translator — agent_dev_logs/DEVLOG.md (timeline index)
> _XML in-place translation (AMČR metadata records; the ALTO option on `research` since 2026-12-06). No open issue (11-28). Closed: #61 2026-11-25 (K4TEL; its export removed with the close,
> `9104bd5`; the digest and plan kept), #46 2026-10-25, #4 2026-10-19, #52 2026-10-13 (the pairs of #4 and #52 removed 2026-11-19; #46's stays,
> cited by `utils.py` and a test); Dependabot's #54 closed 2026-10-21. **Starting set of the pilot phase: v1.7.5-beta** (`17e2832`, 2026-11-04;
> immutable, with `images.json`; atrium-project#77); v1.7.3-beta and v1.7.4-beta were tagged, not released.
> Since: **v1.7.8-beta** (11-06, the Galaxy entry point); v1.7.6-beta and v1.7.7-beta were tagged, not
> released · **v2.0.0-beta** (2026-11-28, `a2559aa`: atrium-project#84's decisions 1 and 2; immutable, with
> `images.json`); then **v2.0.1-beta** (12-02) and **v2.0.2-beta** (12-04). `test` = `master` = `9e2de84`: the research
> split (#76), unreleased until 2.1.0-beta; `research` holds the experiments and takes the files `test` updated by name at
> each tag release. Hub workflows pinned to `0ba471d` (`v1`). Latest entry: 2026-12-18 (v2.1.1-beta prepared, for 21 December; not pushed)_dev_logs/{digests,plans}/53.*`._
> _Per-issue detail: `digests/{46,61}.digest.md` · `plans/{46,61}.plan.md` · `issues/` exports (source of truth; none while no issue is open). Cross-repo/hub
> history lives in `ufal/atrium-project/agent_dev_logs/DEVLOG.md` (deduplicated out of this file)._

## 2026-06-20
- **#4 Translation base model to use** — Opened by K4TEL: explore base models for text-to-text translation (GLM-5.2,
Cohere Command A, and the open-source space).

## 2026-06-21
- **#4** — Posted a candidate comparison (CUBBITT baseline, Command A, GLM-5.2, MADLAD-400, NLLB-200, Tower+, Opus-MT,
DeepL, Google) and a pluggable `TranslationBackend` design; recommendation: prototype Command A (native glossary retires
Tag-and-Protect), MADLAD-400 (Apache-2.0) as the permissive self-host path, keep CUBBITT as default.

## 2026-06-22
- **#4** — Refined free + low-resource plan (adds EuroLLM; phases 0–3; full licensing recipe incl. FastText/vocab NC
traps). Implementation landed: the previously-dead `get_backend` seam wired in (default still `lindat`, zero behaviour
change), the missing `docs/translation-backends.md` written, an `openai_compatible` LLM adapter (one OpenAI-compatible
client → many free providers, prompt-glossary, OCR-faithfulness guards), `eval/bakeoff.py`, and a CTranslate2 scaffold;
217 tests pass; PR body "Closes #4".

## 2026-06-23
- **#4** — Hardening/remediation cycle: anti-truncation `max_tokens`/`max_decoding_length`, CT2 length-ratio
faithfulness guards, word-boundary glossary matching, a fix for the FastAPI `/translate` streaming race (buffer
to in-memory `Response`), one-time XSD schema compilation, `int4` CT2 default for VRAM safety, backend-aware paradata
licensing, and Dockerfile immutability; 220/220 tests green; released **v0.7.0** for practical testing.

## 2026-06-27
- **#4** — Digest+plan refreshed on `test` (`40ff9be`). **v0.8.0** cut around this refresh: per-page ALTO calls instead
of per-block, paradata scripts synced to the atrium-project template, `agent_dev_logs/` added.

## 2026-07-12

* **#4** — API version drift **resolved** (`953e780` "fix version reading"): `_read_tool_version()` at `service/api.py:29-39`
reads `para_config.txt [tool] version`, so `/info` can no longer drift from the release tag.
* Released **v0.8.1** (automatic version reading + the shared `tests/test_para_licenses.py`, dependency bumps); suite at **228 tests** green.
* Digest re-verified against code: the backend architecture is verified live, and what genuinely remains is the
**model-selection answer itself** — run `eval/bakeoff.py` (CUBBITT vs LLM ±glossary) on AMCR + ALTO samples,
live-smoke the LLM backend via CLI + `/translate`, finish the `ct2` permissive recipe (EuroLLM-1.7B / MADLAD-400-3B
conversion) — plus the `docs/translation-backends.md` relocation (verified `docs/` still doesn't exist).

## 2026-07-26

* Hub template sync: `atrium_document.py` test coverage expanded and renamed (`7e7e416`, `36e5a4e`); GHA build test
coverage pushed to 70% via a new 593-line `tests/test_main_high_impact.py` (`4d130b6`); the paradata main-flow logger
fixed then cleaned up (`db2d3c8`/`1de0961`). Version bumped.

## 2026-07-27

* HTTP retry policy tuned for the LLM/CT2 backends: max retries and backoff raised to 10 attempts / 2s (`16e197f`).
Several GHA test-timing fixes (`dd0c00f`, `8bf4b5b`, `6a28704`) — this repo's suite was intermittently timing out in
CI around the same window every other tool repo was hardening its own workflows.

## 2026-07-30 – 2026-07-31: the hub-wide GHA overhaul lands here too, and translator pilots the release path

* The 07-30 "Opus" GHA hardening pass (`ee1c57f`, `5b51738`, `80bc05e`, `32a15cf`) lands cleanly on `test` — this
repo's history has none of the dangling-tag gaps seen in alto-postprocess/nlp-enrich for the same window. The
reusable-workflow references are repinned from `@test` to the hub's tagged **`@v1`** the same evening (`68d4f7f`,
confirmed and version-bumped as **v0.10.2** the next day, `52db490`).
* **v0.10.1** ships first (07-30/07-31), and it is the one the hub's own cross-repo audit had been waiting for: per
`CONTRIBUTING.md`'s changelog, this release **exercises the release path end to end** — the version guard via the
shared `check_version.py`, the post-publish Trivy digest scan + SARIF upload, and the buildkit SBOM/provenance
attestations — with no functional change to the tool itself. `project_state_3007.md` (the hub's 07-30 cross-repo
digest, finding N7) had recommended piloting exactly this, on exactly this repo, for exactly this reason ("lightest
repo — no GPU, no torch, single build target"); translator got there the same day.
* Hub template (`atrium_document.py`) synced twice more (`b95c6f2`, `ac704ad`, `f9ac9ea`, the last adding `doc_id`
handling for JSON).

## 2026-08-01 – 2026-08-02

* Issue logs refreshed twice (`213909d`, `e68b3a7`); **v0.10.3** ships — the end-to-end GHA pipeline for
`atrium_document` JSON input/output is refined and tested against the draft schema.
* **#4** — K4TEL restates the outstanding bakeoff task as a structured research comment: the pluggable backend
architecture (CUBBITT / OpenAI-compatible / CTranslate2) is verified and shipped, but no comparison has actually
been *run* yet. Tasks: execute `eval/bakeoff.py` on AMCR + ALTO samples across CUBBITT / Command A / a chosen
permissive open model; finalize the `ct2` conversion recipe; live-smoke the LLM backend under load. Digest + plan
refreshed to match (`1275b57`).

## 2026-08-03 – 2026-08-06

* Hub template (`atrium_document.py`) synced twice more (`b800613`, `6a2c0c5`, `5ea50da`); `9467f37` fixes a Docker
GHA failure. **v0.10.4** ships (08-06): **`doc_id` is now inherited, never re-derived** — `record_doc_id()` takes
its key from the `--document-json` baseline (falling back to `canonical_doc_id()` only for a standalone run),
because the input here is never the original document: alto-postprocess hands translator
`PAGE_ALTO/<doc>/<doc>-1.alto.xml`, and every downstream artifact (the record, the log's `file` column, the default
output filename, the paradata key, `service/api.py`'s returned filename) needs to agree on the *document's* id, not
the page-file's. Same day: a further "LLM review+fix round by Opus" (`0475809`) plus an e2e-assertion fix
(`b2e3e48`, touching `atrium_document.py`/`main.py`/`service/api.py` and adding `tests/test_atrium_document.py`);
`ruff.toml` hardened (`2e12b28`).

## 2026-08-18 – 2026-08-20

* Routine dependency bumps (pip-deps group, `067bc7a`/`a39e08c`). GHA hardening cluster matching the same pattern
across the ecosystem this week: `103bb1d` fixes workflows, `f25ad8d` re-aligns the hub template, `0f367b0` is a
further Opus-reviewed round. **v0.10.5** ships (08-19/08-20): re-vendored `atrium_document.py` (`set_source()` now
fills sub-keys a partial first write left unset); `.coveragerc` stops excluding `service/*` — **the exact directory
where a `backend`-less `/translate` had been returning HTTP 500** — with the coverage floor held at 81% against a
re-measured 82.87%. `scheduled-smoke.yml`'s docstring corrected to say what it actually checks (fresh-install
dependency drift via the same hermetic suite as the PR lane — **not** integration coverage; the live-backend gap
that let the 500 ship in the first place is still open) and made skips visible with `-rs`. Concurrency scoped by
`github.event_name`; `release.yml` gets its own concurrency group.

## 2026-09-03

* Routine dependency/action bumps (pip-deps group `#43`, `softprops/action-gh-release` `#44`). No functional change;
`test`/`master` converge at `dae197a`.

## 2026-09-07

* **State**: 1 open issue (#4), unchanged in scope since the 08-02 research comment — the bakeoff has not been run.
`test` and `master` both at `dae197a`, **v0.10.5**. Confirmed live: the hub reusable-workflow reference is pinned to
`@v1`. This repo was the first in the ecosystem to actually exercise its tag-gated release guards (v0.10.1,
07-30/31) — the hub's own audit had flagged that path as universally untested the same day. The two things worth
tracking forward: the still-unrun `eval/bakeoff.py` comparison (#4's actual remaining work), and the known
"`backend`-less `/translate` → HTTP 500" gap that `.coveragerc` now measures but which no live-backend integration
test yet catches.

## 2026-09-07 – 2026-09-12: the twelve-factor sub-issues land, none of them visible on GitHub

Five of `ufal/atrium-project#53`'s sub-issues were implemented here in six days, straight onto `test` — no PR, so
nothing auto-closed or referenced them and every one still reads `open`. Recorded here because the issue tracker
does not record it. Full audit in the hub's `agent_dev_logs/digests/53.digest.md`.

* **`e731e55` (09-07) — factor IX, hub #55.** The `api` Dockerfile stage, so a runnable API image exists to publish
at all: before this the service was reachable only through a compose `entrypoint:` override on the batch image.
`STOPSIGNAL SIGTERM`, `HEALTHCHECK` against the vendored `service/healthcheck.py`, and `serve_lifecycle`'s drain —
`/ready` flips to 503 the instant SIGTERM arrives, in-flight translation finishes before `models.clear()`.
* **`b0116d9`/`30d986e` (09-09) — hub #54.** `atrium_rocrate.py` vendored and brought under `para-drift`.
* **`6e77466` (09-11) — factor VII, hub #58.** `$PORT` honoured. The entrypoint baked `--port 8000` into an
exec-form array where no shell exists to expand a variable, while the manifest handed to ARÚP/ARÚB declares
`env: PORT` and `healthcheck.py` already read it — so setting `PORT` moved the *probe* and not the listener, and
the container reported unhealthy forever. `ENTRYPOINT ["python", "-m", "service.api"]` with `HOST`/`PORT`/`RELOAD`/
`GRACEFUL_SHUTDOWN_S` read in `__main__`. `-m` and not a script path: a script launch puts `sys.path[0]` at
`/app/service`, and `from main import ...` then fails before the app is built.
* **`ca1bd7d` (09-11) — factor IV, hub #63.** `TRANSLATION_URL` (with `LINDAT_BASE_URL` as an alias) and
`UDPIPE_URL` resolved at **construction**, not import — which is why the integration lane added later needs no
`importlib.reload`. `service/api.py` reports the *resolved* endpoint in paradata rather than a literal.
* **`d8155b7` (09-11) — factor III, hub #60.** The first `.env.example`.
* **`8aeac5f`..`8ed9fc8` (09-12) — factor XI, hub #61.** The logging contract: one `basicConfig` in `__main__`,
stdout, `LOG_LEVEL`, and the vendored `tests/test_logging_contract.py` guarding it by AST rather than at runtime.

## 2026-09-13→15: the base image blocked a release, twice, in two repos

Not a code defect — a defect in what the build *inherits*. `python:3.11-slim` is a floating tag and nothing in this
ecosystem bumps it (no repo declares a `docker` dependabot ecosystem; `docker_gha_roadmap.md` H6), so the base layer
is whatever Docker Hub last rebuilt. On 2026-09-13 that layer carried `perl-base` 5.40.1-6 with three FIXABLE
CRITICAL CVEs — CVE-2026-13221, CVE-2026-42496, CVE-2026-8376, all fixed upstream in 5.40.1-6+deb13u1.

The hub's release gate (`docker-tool.reusable.yml`, "Fail the release on fixable CRITICAL vulnerabilities") blocks
exactly that class, and because the promotion step is `if: success()`, **a blocked release still publishes — by
digest only, with no `:<version>` and no `:latest` tag**. That is what happened to `v1.0.0-beta` here, on both
matrix targets.

Two things made it hard to see, and both are worth remembering:

* **The gate is `if: startsWith(github.ref, 'refs/tags/')`.** The identical commit passes on `master` and on `test`.
  Only a release is stopped, so the failure appears at the worst possible moment and never during development.
* **A cache-served apt layer looks correct and patches nothing.** The build uses `cache-from: type=gha`, so the
  `apt-get upgrade` had to sit *below* the `ENV` block embedding `ATRIUM_RUNNER_REF` — CI passes that as
  `github.ref_name`, unique per release tag, which busts the layer on every release and only on a release.
  `tests/test_dockerfile_security_layer.py` pins that ordering, because it is invisible on inspection.

`v1.1.0-beta` (`d0c1572`) released green on 2026-09-14 with the fix — run 34865984128, gate and promotion both
green on both targets. **This repo was the only one that got the fix.** On 2026-09-15 `atrium-nlp-enrich` hit the
identical three CVEs on `v0.20.2` (run 34970419474) across all three of its matrix targets, for the same reason.
The layer has since been ported to the remaining four repos and the test promoted to a para-drift canonical file
(`docs/templates/shared/MANIFEST.json` row 17), so a repo that loses it goes red before a release rather than
during one. (atrium-project#53)

## 2026-09-13: pre-production hardening

Prompted by a production-readiness review rather than by a filed issue. Five defects that the test strategy could
not see, because each lived in a place the suite was structurally not looking at; each fix was confirmed by
reintroducing the defect and watching the new guard go red. Detail and evidence in the hub's
`agent_dev_logs/digests/53.digest.md` (the `digests/12factor.digest.md` this line used to cite was never written).

* **The retry policy was not configuration.** `http_retry.py` clamped its own arguments *upward*
(`max_retries = max(10, max_retries)`), so `LINDAT_MAX_RETRIES`, `LINDAT_BACKOFF_BASE_S` and their `LLM_*` twins
were read and discarded below the floor — factor III, in the code that `.env.example` had just documented. The
effective policy was 11 attempts backing off 2+4+…+1024 = **2046 s for one failing chunk**, which no `/translate`
could survive against `GRACEFUL_SHUTDOWN_S=20`: the drain contract #55 had just built was unreachable in the
failure case it exists for. `test_translator.py` and `test_llm_backend.py` had both been updated to assert the
clamped 11 and to call it "10 default retries"; the declared default was always 4.
* **`/translate` read the whole upload before checking its size**, so the 413 was unreachable for exactly the
inputs it existed to refuse. Now read in bounded chunks, with a `Content-Length` envelope pre-check.
* **The batch CLI always exited 0** — every failure path was a bare `return`. A Kubernetes `Job` reported success
for a run that translated nothing. Now `0`/`1`/`2`/`3`.
* **A failed FastText load was swallowed**, after which `detect()` answered `("en", 0.0)` for every document while
the service reported itself healthy — the failure mode of an egress-restricted cluster specifically. Now recorded,
logged once, and reported by `/health?deep=true`. Declared rather than fatal, since a deployment that always passes
`--source_lang` never consults it.
* **The release zip could not start.** It omitted `atrium_document.py` and `service/atrium_service.py`, both
imported by the entry points — `ModuleNotFoundError` on the primary download path for anyone not using the
container (factor V, in the part #62 did not reach).

Also: the ecosystem's last 3.12 CI lane moved to 3.11 (**hub #64** — grepping `python-version` across all six repos
now returns 3.11 and nothing else); `.env` actually reaches the container (`env_file`, verified by rendering
`docker compose config` — the previous file silently dropped `LOG_LEVEL`, `ALLOWED_ORIGINS` and `MAX_UPLOAD_MB`);
`tests/integration/` closes the live-backend gap `scheduled-smoke.yml` had been naming in its own docstring since
August; and the README finally documents Docker, the API, the environment and deployment, having contained none of
them.


## 2026-09-26

- **#46 — ALTO alignment regression, root-caused and fixed.** The `8522167` sample refresh ("TODO: fix alto alignment")
produced 2489 blanked `String`s in replace mode and 1300 in append, against 224 in the June v0.5.0 sample. Three causes,
measured on the committed logs:
  * **LINDAT answered HTTP 200 with garbage** — one Czech word (`"pravidla"`) repeated up to ~150 times, for headings and
    whole sentences, on the ALTO *and* the metadata path (11–12 of 37 fields), **nondeterministically** (the same field
    was garbage in one run and fine in the next; the four sample runs overlapped in time). No backend checked content.
  * **The aligner trusted unvalidated anchors.** Page-level batching (v0.8.0, after the June run: 2084 s then vs 614 s
    now) sends all line anchors of a page as one request and checked only its line count. Degenerate anchors are never
    logged, so the damage was invisible: in the append run only 21 blocks had garbage block text, yet 368 lines got
    0 tokens next to lines holding 60–70.
  * **Append mode lost the source** (it was replace + `LANG="en"`), and replace left ABBYY's `LANG="cs"` on English.
- Fix: `processors/quality.py::degeneration_reason` (0 false flags on June's 1193 blocks / 2069 lines / 37 fields;
  every looping block and field of both September runs caught); `LindatTranslator` re-requests degenerate replies
  (`LINDAT_GUARD_RETRIES`); LLM/CT2 guards raise the new `DegenerateTranslationError`; batches are accepted only when
  every item is plausible; line anchors are validated against their own source line and replaced by a proportional share
  when unusable; failed blocks/anchors/fields are **flagged and re-run at the end of the same document**
  (`TRANSLATION_RERUN_ROUNDS`, `TRANSLATION_RERUN_DELAY_S`) and kept as source if they never recover; the `_log.csv`
  gained a `status` column (`ok` / `rerun` / `approx_alignment` / `untranslated`) and is written in document order.
  ALTO append now keeps `CONTENT` and adds `<ALTERNATIVE PURPOSE="translation:en">`; replace relabels existing `LANG`.
  `data_samples/` still need a refresh against the live endpoint (unreachable from the development sandbox).
- **#46 — source-language identification refined.** A real `--source_lang auto` refresh logged FastText naming
`krc`, `yue`, `bod`, `epo` and `swh` for short blocks of the Czech sample. Causes: unmapped ISO 639-3 codes passed
straight through as the source language; the ALTO path ignored the confidence score (only metadata applied a
hard-coded `0.2`, which paradata recorded for both); and any detection failure answered `en` — the target — leaving the
block silently untranslated (every block, on a host where the model download fails). New `processors/language.py`
resolves each block/field as *detected* (≥ 20 letters, score ≥ 0.5, a language the backend can translate) → its own
`LANG`/`xml:lang` *hint* → the *document* language (resolved once) → the *default source language*
(`--default-source-lang` / `default_source_lang` / `DEFAULT_SOURCE_LANG`, `cs`). Per-document log line of what was
overridden; `translations.detected_source_lang` in the Document JSON; the real policy in paradata;
`eval/langid_report.py` to tune the thresholds where the model is available. Offline run with a FastText stand-in:
0 UDPipe "no model" warnings (HEAD: `bod, epo, krc, swh, yue`) and no bogus `LANG` in append output (HEAD: 8 blocks).
- **#46 — why LINDAT "fails from time to time".** Sequential runs after the fixes showed the first request of every
batch degenerate and its byte-identical re-request succeed, two runs agreeing reply for reply (same inputs, same token
counts). Deterministic garbage cured by an identical retry = **one broken replica behind a round-robin balancer**;
the "random ~30 %" of the concurrent 2026-09-26 sample runs was the same thing with the alternation scrambled.
`eval/lindat_probe.py` sends one text N times (fresh connections and one keep-alive session) and prints the ✓/✗
pattern and a verdict to hand to the LINDAT operators. Client side: the first re-request is now immediate (back-off
only from the second — sleeping cannot reach another replica), recovered rejections log at INFO, and `main.py` reports
one `LINDAT: N degenerate reply(ies) re-requested` line per document (+ `lindat_degenerate_replies` in paradata).
- **#46 — the broken replica, confirmed.** `eval.lindat_probe` against the live `cs-en` model (11:51 UTC): fresh
connections and one keep-alive session both `✗✓✗✓✗✓✗✓✗✓✗✓`; bad replies 109 tokens of `pravidla` in ~1.6 s, good
ones ~0.3 s, `Server: nginx/1.30.1`. The balancer rotates per request even inside a connection, so the client cannot
avoid the replica; the immediate first re-request always reaches the healthy one (append run: 101 re-requested, all
recovered). Left for the LINDAT operators.
- **#46 — the `_log.csv` was empty for the whole run.** It was opened with `"w"` when a document started and filled
when it finished (rows are buffered for document order), so `4a44fb6` committed both ALTO logs as 0-byte files
mid-run. `main.py` now writes `<doc>_log.csv.partial` and `os.replace`s it once the XML is written; a failed
document keeps its previous log. `*.partial` is git-ignored.
- **#46 — merged table cells shifted a column.** The first complete ALTO log (`b334b65`, append) had 2095 rows all
`ok`, 7 with no translation — all on page 76, in two 42-line table columns whose block translation merged repeated
cells (39 and 38 words). A split only cuts the block translation, so from the first merged cell every line showed its
neighbour's number, and the last lines none. `utils.py::_block_is_starved` (fewer words than lines of text — prose
never gets there) now sends such a block line by line, each cell from its own Pass-2 translation
(`_line_by_line_buckets`); a cell without a usable one keeps its source (`untranslated`); `--fast-align` flags the
block `approx_alignment`, and no line with text is ever empty *and* `ok`. Offline replay of the sample with a
cell-merging stub: only page 76 changes, every number on its own row.
- **`v1.2.0-beta` released** (`3f2f1b6`); both ALTO and both AMCR sample sets refreshed from the live endpoint
(ALTO 2095 rows each, 0 blank, page-76 cells in place; AMCR 15/15 per mode, 37 degenerate replies recovered per run).
- **#46 — production-readiness review.** Four things that would have gone wrong in the production run:
  * **Records understated their licence.** The record took the paradata licence block before the backend's
    components were logged (after the first file in `main()`, after the call in `/translate`), so the first record of
    a run — every record of a one-page pipeline stage or a service call — said CC BY-NC 4.0 (FastText only, or "no
    components recorded") for a CC BY-NC-SA 4.0 run. Visible in the committed ALTO record and the first AMCR record
    of each run. `main.log_backend_components()` now runs before `doc.add_license_detail()`; both callers share it.
  * **`--xsd` could not load AMCR 2.2**: its `xs:import` of `http://www.w3.org/2001/03/xml.xsd` needs HTTP, which
    lxml 6.1.3's libxml2 2.14.6 does not have — every `--xsd` run on AMCR exited "XSD schema load failed".
    `load_xsd` now resolves imports in Python (`_SchemaImportResolver`; the XML-namespace schema served locally).
  * **`--xsd` validated the OAI-PMH envelope**, so even an untouched record failed at the root; each `oai:metadata`
    payload is validated now.
  * **The API image name in the docs does not exist**: `atrium-translator:<version>-api` → the published
    `atrium-translator-api:<version>` (README, `service/README.md`, compose; the hub's K8s template too).
  With `--xsd` working, the `maxOccurs` question is answered: AMCR 2.2 accepts the samples as source (15/15) and as
  replace output (15/15), and rejects append output (0/15 — `xml:lang` not declared on the free-text fields, the
  repeated element not allowed). ALTO append validates against ALTO 3.1. Kept both modes and the `replace` default;
  append on AMCR records warns once per run.

## 2026-09-26 (AMČR baseline) — atrium-project#67 and motyc on #46

- **What arrived:** [atrium-project#67](https://github.com/ufal/atrium-project/issues/67) (motyc, AMČR): close #46
  *"after our production run on 1.2.1-beta"*; finish #4. On #46 (16:32): the run will check **`metadata-en` only** —
  free-text fields through their XPaths, **`replace`**, `--xsd` AMČR 2.2; vocabulary fields take AMČR's own English
  labels and are not translated; ALTO is not in the pilot; please run the **`live-backend`** job once; the self-hosted
  **`ct2`** backend to discuss on 30 September. **Adopted by ÚFAL as binding.**
- **Dev logs:** `46.*` 🔒 **close-out after AMČR's run** — the corpus, mode, schema, vocabulary and artifact questions
  marked answered; three steps left (ÚFAL dispatches `live-backend`; AMČR runs; close). The digest's "opener only" is
  replaced by the seven comments. `4.*` ✅ **finish** — target 2026-10-15 (K4TEL, 09-08); bake-off weighted to AMČR
  `metadata-en`; `ct2` as a 30 September decision step; versions → v1.2.1-beta.
- **Carried to the hub:** the translator's hardcoded limits (chunk 4000, language-id 2000 characters, ct2 2048 / 40,
  LLM timeout 120 s) are in hub #53's limits table; the seed and `CreateAction` asks in hub #67.
- **Not pushed: files delivered in chat.**

## 2026-09-27 — limits, seed test, ct2 on the cluster

- `88a926b` (hub #68): a `/translate` test that a seed keyed unlike the upload is accreted onto, not returned
  untouched — the translator already did it right. `0551e34` / `160f4a4` (hub #53): every limit declared in
  `tool_limits.py` (`TRANSLATION_CHUNK_CHARS`, `LANG_ID_*`, `LINDAT_*`, `LLM_*`, `CT2_*`), reported in `/info`,
  echoed as `limits_applied` / `X-Atrium-Limits-Applied`; the `/translate` error body is `{status, reason, detail,
  errors|limit}` now. `4afa1e7` / `4964e76`: `process_metadata_xml` logs instead of printing.
- `4341b8f`: the EuroLLM path uses the checkpoint's Hugging Face tokenizer and chat template. `1e1ce67`: K4TEL's
  first real `ct2` run (EuroLLM-1.7B int8, CPU) committed as the AMCR replace samples — 15/15 valid against AMCR 2.2,
  7 fields `untranslated`, and (found 2026-09-28) the prompt glossary inside 13 of the 30 `ok` ones.

## 2026-09-28 — #46 close-out check; hub #6 CC0; hub #70 reserved

- **#46, ÚFAL side: nothing left in the code.** A four-dimension review of `test` (limits · production path ·
  docs/config · `ct2`), each finding checked by a verifier (28 of 31 agents finished; the 3 cut off were settled by
  hand), found the shipped `config.txt`'s `formats = alto.xml` turning a `--xpaths` run without `--formats` into an
  ALTO run that exits 2 (in v1.2.1-beta too — AMČR passes `--formats xml` there), and the CLI without a log handler
  since `4afa1e7` (the `--xsd` verdict invisible). Fixed, with the `ct2` prompt leak, `jinja2`, the tokenizer
  directory, NMT inputs, ct2 paradata, the decoding budget, a declared `UDPIPE_TIMEOUT_S`, an end-to-end limits test,
  and the docs/config contradictions (precedence, append validity, 413 wording, `/translate` without vocabulary).
  Detail: `digests/46.digest.md` "ÚFAL-side close-out check". Suite 896 → **934 passed**.
- **Hub #6:** AMČR stated the `heslo` vocabularies and TEATER are CC0 → `amcr_vocab`, `teater_data` = `CC0` in
  `para_config.txt`; a EuroLLM + glossary run resolves to MIT, LINDAT stays CC BY-NC-SA 4.0.
- **Hub #70:** `entities[].translation_en` documented as reserved (unwritten until #70 decides after the pilot).
- **Samples:** the AMCR replace folder stays the `ct2` run, documented as such; the stale LINDAT record left its
  `paradata/`.
- **Version:** `para_config.txt` / `CITATION.cff` → v1.2.2-beta (`check_version.py --tag v1.2.2-beta` passes).
- **Not pushed: files delivered in chat.**
- **v1.2.2-beta tagged** (`d8d72b5`, K4TEL): the files above plus a LINDAT refresh of the AMCR replace samples in the
  production shape (`--source_lang cs`, `--xsd` AMCR 2.2; run `260928-110452`, 15/15, all `ok`). Verified green.
- **After the tag (on `test`):** `data_samples/README.md` describes that LINDAT run (it still described the `ct2` one)
  and the stale `ct2` record left `paradata/`; `--xsd` verdicts recorded (`xsd_validation`, a summary line,
  `--xsd-strict` / `XSD_STRICT`); `/translate` refuses a declared over-size request before the body is parsed; the
  `split` note counts segments; the service loads a `ct2` model at startup under a load lock. Files delivered in chat.

## 2026-09-30 — atrium-project#72 round 1: the production image declared
* `.github/production-image.json` (the `api` target: `service/api.py`, `main.py`, `utils.py`, `tool_limits.py`,
  `processors/*.py`), checked by the hub's `tools/ci/image_closure.py` in workflow-lint; `docker.yml` names `api` as
  the production target. Revendored `atrium_openapi.py`, `service/atrium_service.py`, `tests/test_openapi_contract.py`
  (the release gate's declared-rename rule).
* Tag draft: `v1.3.1-beta`. **Not pushed: files delivered in chat.**

## 2026-10-07 — Dangling section references (#4)
* `processors/ct2_translator.py` and `eval/bakeoff.py` cited "§5" and "§6" of `docs/translation-backends.md`, which
  has no numbered sections (milestone T3.4.1 checklist). They now name *Licensing matrix (informational)* and
  *Suggested next steps* under *Recommendation*.
* **For atrium-project#58:** the deliberate red run's `Dockerfile` (a baked `--port 8000` in the `api` ENTRYPOINT,
  `ENV PORT=8000` kept), for a throwaway pull request into `test`, closed unmerged.
* **Checks:** `-k "ct2 or bakeoff"`: 82 passed, 1 skipped; ruff clean.

  Files delivered in chat; pushed as `b546888`.

## 2026-10-07 (evening) — #4: two of the findings of 09-28 that the guard missed
* **The detector reads one more thing.** `processors/quality.py::mixed_script_word`: a word whose letters are both
  Latin and Cyrillic (`Ostrůв`, logged `ok` in the 09-28 `ct2` run) is degenerate for every backend, so it is
  re-requested, flagged, re-run and, if it never recovers, kept as source. A word the source itself contains is
  exempt, other scripts are left alone (`α-křemen`, `ΔT`), and text is compared composed, so a decomposed `ů` does not
  split a word. Calibration on real output: of the 4,264 logged rows of `data_samples/` it rejects one, the `Ostrůв`
  row (the same single word is the only mixed run in 693,902 letter runs of the repo's text files).
* **The re-run no longer repeats the request.** `ct2` decodes deterministically (EuroLLM greedy, NMT beam 4), so a
  flagged segment asked for again after the cool-down returned the same reply. `CT2Translator.retrying(round)`
  (thread-local, because the service shares one backend object) is entered by `utils._translate_one(…, attempt)` from
  both re-run loops. Inside it the beam widens: NMT 4 + 2n (cap 12), EuroLLM beam 2 + 2n in place of greedy.
  Backends without the method are called as before. **Not measured:** whether it recovers more on real EuroLLM
  output. There are no model weights here and the stub engines record only how they are called; that is for the
  bake-off.
* **Still open for the bake-off, unchanged:** "klášter" as "convent", "Terénní rampa" left in the middle of a text,
  the 4 short fields kept in Czech.
* **Checks:** without the new rule 8 tests fail, without the hook 5, without the widening 2; whole suite 1068 passed,
  3 skipped; ruff check and format clean. README, `service/README.md` and `docs/translation-backends.md` say the same.
* **Dev logs:** the pairs of #4 and #46 refreshed.

  Files delivered in chat; pushed as `a9ad269`.

## 2026-10-08 — Digest and plan for #52
* **#52** (an unsupported source language is translated as Czech without telling the caller): read on `ef3b311`.
  A confident detection of a language the backend cannot translate (`la` 0.97, `hu` 0.99 under LINDAT) takes the
  same fallback as an untrustworthy guess and ends as `default` → `cs`, logged `ok`; the only trace is the
  per-document WARNING line. The plan separates the two cases (basis `unsupported`) and, for option (b), keeps the
  source text, logs `untranslated` and notes it in `limits_applied` as `skipped` — the path a degenerate reply
  already takes. Option (a) has no `limits_applied` effect to use without a shared-module change.
* **Dev logs:** `digests/52.digest.md`, `plans/52.plan.md`.

  Files delivered in chat; pushed as `dfbee95`.

## 2026-10-09 — #52 reported (option (a)); `load_vocab.py --from-release`; v1.4.0-beta
* **#52**, option (a): report, still translate from the fallback.
  * `processors/language.py`: `Resolution.unsupported` is the first confident two-letter candidate the backend cannot
    translate, when no accepted candidate was found; the language used is unchanged. `LanguageTally` lists them in
    the log line ("identified as a language the backend cannot translate, translated from the fallback: la×1").
  * `utils.py`: the `_log.csv` status `unsupported_lang` (metadata rows; every line of an ALTO block; an
    `untranslated` row stays `untranslated`) and the record's `translations.unsupported_source_langs`, on `auto` runs.
  * Tests: `tests/test_unsupported_language.py` (7), `tests/test_language.py` (4 new).
* **`load_vocab.py --from-release VERSION [--asset PATH|URL] [--sha256 HEX]`** (atrium-project#72): builds the CSV from
  atrium-keyword-extract's `atrium-vocabulary-<version>.zip` (`amcr_flat.csv`, `teater_flat.csv`), verified against
  the `.sha256` beside it; exit 3 on a mismatch. `tests/test_load_vocab_release.py` (7). `data_samples/vocabulary.csv`
  is not regenerated: from today's flat files it would hold 4,952 pairs instead of 5,087 (159 fewer, 24 new, 11
  retranslated), which is AMČR's call.
* **Docs:** README (language identification, the status table, `--from-release`), `docs/translation-backends.md`.
* `atrium_document.py`, `atrium_document.schema.json`, `service/atrium_service.py`,
  `tests/test_document_originators.py` and `tests/test_schema_freeze.py` re-vendored from the hub;
  `service/openapi.json` regenerated.
* **Version `v1.4.0-beta`:** `CITATION.cff`, the `CONTRIBUTING.md` row, `para_config.txt`, the spec's `info.version`.
* **Checks:** 1102 passed, 3 skipped; ruff check and format clean; spec current; image closure OK.
* **Dev logs:** the pair of #52 refreshed.

  Files delivered in chat; pushed as `860a140`, tagged `v1.4.0-beta` at `05e869c`.

## 2026-10-13 — Shared modules re-vendored (atrium-project#51, atrium-nlp-enrich#41)
* `atrium_rocrate.py`, `atrium_vocab.py`, `atrium_document.schema.json`, `service/atrium_service.py`,
  `tests/test_atrium_rocrate.py` and `tests/test_schema_freeze.py` re-vendored from the hub:
  * the crate names AMČR/TEATER concepts by their source URIs, from `teater_category_ids`, and no longer mints
    `w3id.org/atrium/theme/<label>`;
  * the schema declares `enrichment.items[].teater_category_ids`;
  * the registry's theme maps follow keyword-extract's taxonomy;
  * the shared 502 text says when to retry.
* `service/openapi.json` regenerated (the record schema and its sha, the 502 description). No behaviour change, no
  release.
* **#52's docs, before closing:** `README.md` lists `translations.unsupported_source_langs` and says the vocabulary
  switch now waits on AMČR accepting the asset's list, not on a release; `service/README.md` says where the signal
  is (the record sent back, not `limits_applied`) and that `source_lang=auto` reports it; `main.py`'s status comment
  and `data_samples/README.md` list `unsupported_lang`.
* **Checks:** the API-contract and vendored shared tests, 219 passed; `tests/test_unsupported_language.py` and
  `tests/test_language.py`, 49 passed; the tests that read the READMEs pass; ruff clean.

  Files delivered in chat; pushed as `9a8b722`.

## 2026-10-15 — Issue logs of #4 and #46 consolidated
* **#4:** one Status and one "Where it stands" section; the dated sections collapsed into History.
  * Since 10-07: the two guard changes are released in `v1.4.0-beta`.
  * AMČR's answer on atrium-project#72 (10-13) adds a bake-off arm: the OpenAI-compatible backend as a translation
    alternative to LINDAT, fed the vocabulary with its descriptions. Today it injects bare pairs
    (`processors/llm_translator.py:219-247`), and `/translate` loads no vocabulary (`service/api.py:317`). The plan's
    phase B carries both.
  * The milestone's 15 October date is passed; the thread moved the target to the end of October.
* **#46:** the AMČR recipe is checked on `v1.4.0-beta` (the batch image, `--xsd --xsd-strict`). `live-backend` has
  never been dispatched: `integration.yml` has run on push and pull-request events only.
* **Found:** `data_samples/in-place_translated_files/xml/` holds the `ct2` EuroLLM run `260928-113756` (`0962214`).
  `data_samples/README.md:23` names the LINDAT run `260928-110452`. Both pairs carry the fix: restore the LINDAT
  folder, or let the README name the `ct2` run (#4 plan A.2).
* No code change.

  Files delivered in chat.

## 2026-10-18 — #4 phase B: the curated vocabulary with descriptions, refused pairs, the bake-off kit
* **The vocabulary is keyword-extract's curated list** (atrium-project#72: AMČR, 13 October; K4TEL, 15 October).
  * `load_vocab.py --from-release` keeps only the pairs of the asset's `vocabulary.csv`. Each pair takes the identity of
    the concept that won it in `union_nested.json`; the flat match is used only for the 12 TEATER headings the union does
    not list. That fixes `papír`, `archeolog` and `latina`, whose first flat match is a record keyword-extract excluded.
  * A new optional sixth column, `description`: `note_en`, else `note_cs`, from `*_flat.json`, on one line, cut at a
    word to `--description-chars` (default 500). `processors/vocab.py` reads it **by header name only**, so a
    headerless wider file (keyword-extract's `scheme` sits in column 6) never passes for one.
  * An asset without the curated list is refused (exit 3). A curated pair in no harvest is kept without provenance,
    with a warning.
  * `data_samples/vocabulary.csv` rebuilt from `v1.3.0-beta` (asset sha256 `948d7d37…`): 4,715 pairs (was 5,087;
    396 dropped, 24 added, 18 retranslated, 93 with new provenance), 1,961 with a description.
* **The LLM backend gets the descriptions** (AMČR: "the vocab (including descriptions) as one of the inputs").
  * `LLM_GLOSSARY_DESCRIPTION_CHARS` (a limit, default 0 = none, in `/info`): a matched term with a description reads
    `kostel = church (description: …)`, and the prompt says the description is context only. A longer one is cut at a
    word, with a `trimmed` note. `ct2` never gets descriptions (test).
  * `LLM_EXTRA_BODY`: a JSON object merged into every request. The client's own fields win, and a malformed value
    stops the backend. It is how the bake-off turns Qwen3.8's thinking off.
  * `LLM_LICENSE_COMPONENT`: the `para_config.txt` component recorded for a self-hosted model instead of `llm_api`.
    Qwen3.8's row waits for its licence to be read off the model card in the bake-off prep.
  * `LLMTranslator.describe()` (model, provider, endpoint host, description cap, extra-body keys; never the key) goes
    into the paradata of the CLI and of `/translate`, which recorded no LLM model before.
* **`/translate` can apply a vocabulary:** `VOCABULARY_PATH` (default empty: unchanged). A value that names no usable
  CSV stops the service at startup with the fix in the message. `/info` reports `vocabulary {file, terms,
  with_description, sha256}`, an additive spec change (compare: compatible). Whether the image sets it waits on the
  bake-off.
* **An untranslatable language pair is refused, never rerouted.** `_basic_translate` sent any pair LINDAT lacks to
  `cs-en` without a word: `cs→it` wrote English into `_it.xml`, `hu→en` translated Hungarian as Czech (the defect AMČR
  named in its report of 30 September, item 8).
  * `processors/language.py` `language_pair_problem()`.
  * CLI: exit 1, naming the pairs offered (in `auto` mode it checks the fallback language); also for a missing
    `--vocabulary` and a backend that cannot start.
  * Service: 422 with `reason: null`, `cause: "unsupported_language_pair"` and the offered sources in `errors`. No new
    reason code, no shared module touched.
  * `UnsupportedLanguagePairError` (a `TranslationError`, never per segment) is the backstop. Codes such as `CS` and
    `ces` are read as `cs`.
* **The samples say what they are** (#46, #4 plan A.2). The `ct2` run `260928-113756` moved to
  `data_samples/ct2_translated_files/xml/`; `in-place_translated_files/xml/` is the LINDAT run `260928-110452` again,
  restored from `d8d72b5`. Updated: `data_samples/README.md`, `.dockerignore`, a test comment.
* **`eval/bakeoff.py`, ready for the cluster.**
  * Run options: `--label` (one variant per run), `--kinds`, and `--combine` (merge the runs; the first is the baseline).
  * Outputs: `seconds` and `chars_per_s`, `<out>_by_kind.csv` (the metadata fields and the ALTO blocks are never
    averaged together), and `<out>.meta.json` (what ran: `describe()`, vocabulary sha, commit, warm-up).
  * Changed defaults: `--source_lang` is `cs`, and `auto` is refused; terminology is counted at word boundaries.
* **The bake-off kit (job T1, not committed):**
  * `issue4_bakeoff_prep.sh`, for a networked node: a venv, EuroLLM-1.7B/9B, Qwen3.8-27B and -FP8, Qwen's licence
    printed, the vLLM check.
  * `issue4_bakeoff_job.sh`, the staged Slurm job: LINDAT if reachable; ct2 1.7B and 9B; Qwen3.8 on a local vLLM
    without and with descriptions; combine; the AMČR samples again; the live-backend lane if reachable; a report.
  * Dry-run here with stubs: the skip paths, the markers, combine and report work.
* **Docs:** README (the refusal, `--vocabulary`, the `description` column, `--from-release` on `v1.3.0-beta`),
  `service/README.md` (`VOCABULARY_PATH`, `LLM_EXTRA_BODY`, `LLM_LICENSE_COMPONENT`, the new limit; `UDPIPE_URL`'s row),
  `.env.example`, `docs/translation-backends.md` (the curated vocabulary and descriptions, the refusal; Recommendation
  and next steps rewritten for the bake-off).
* **Checks:** 1158 passed, 3 skipped; ruff check and format clean; spec current; `bash -n` and shellcheck clean on
  both scripts.
* **Not done:** no version bump. v1.5.0-beta follows the bake-off, once immutable releases are on in this repository
  (atrium-project#72). The milestone's date (15 October) is not moved here.

  Files delivered in chat.

## 2026-10-18 (evening) — #4 job T1 read; the runtimes fail fast now; T1b
* **Job T1** (7143997, dll-4gpu1; the round above, pushed as `97a7bb3`/`0a64328`):
  * `lindat`, the baseline: 1,230 segments (37 metadata fields + 1,193 ALTO blocks), 0 failed, terms 229/232, numbers
    0.993, length ratio 1.03, 2,508 s. The live lane (#46): 4 passed, 3 stub-only skips.
  * `ct2` 1.7B and 9B: every segment failed with `libcublas.so.12 is not found` (CTranslate2 4.8.3 needs CUDA 12
    cuBLAS; the venv's torch is CUDA 13). `warm()` had loaded the models, so both stages were marked ok.
  * LLM: vLLM 0.31 refused Qwen3.8's default `max_num_seqs` (1024 against 639 Mamba cache blocks; a hybrid model).
  * Also: a second job (7143998) wrote into the same folder; `test` lacks the LINDAT replace folder its README
    lists; the cluster's vocabulary sha (`1d7af821…`) is the CRLF file's LF form.
* **Fail fast, with the fix:**
  * `CT2Translator.warm()` runs one short generation after the load; a failure is a `TranslationError` naming CUDA
    12's cuBLAS (`nvidia-cublas-cu12` + `LD_LIBRARY_PATH`) or `CT2_DEVICE=cpu`. The CLI now calls `warm()` after the
    pair check (exit 1), as the service does at startup.
  * `eval/bakeoff.py` exits 2 when a variant cannot start, fails `--max-consecutive-failures` (default 10) segments in a
    row with the same error (nothing written), or fails every segment.
  * `load_vocab.py` writes LF (`lineterminator="\n"`); a test pins the committed file.
* **Docs:** the cuBLAS note in `requirements-ct2.txt`, `.env.example`, `service/README.md` and
  `docs/translation-backends.md`; the refused pair's row in `service/README.md`'s error table (atrium-project#77).
* **The LINDAT replace samples** restored from `d8d72b5` again.
* **Job T1b** (scripts re-delivered): prep installs `nvidia-cublas-cu12`; the job takes a lock per `OUT`, puts the
  venv's cuBLAS 12 on `LD_LIBRARY_PATH` (else `CUDA_MODULE`; without it the `ct2` stages are skipped), serves vLLM with
  `--max-num-seqs 64`, clears a label's old outputs, combines only finished runs (`runs/<label>.done`) and records
  Qwen's model-card licence. Re-run: `FORCE=1 ONLY="20 21 30 40 50 90"`.
* **Checks:** 1170 passed, 3 skipped; ruff clean; `bash -n` and shellcheck clean; the job dry-run here with a stub
  interpreter (lock, skip, `.done`, combine).

  Files delivered in chat.

## 2026-10-19 — #4 job T1b read: no glossary ever reached Qwen; ct2 on a Blackwell GPU
* **Job T1b** (7144164, dll-4gpu1, `54d81cf`):
  * LLM arms (Qwen3.8-27B bf16, vLLM 0.31): 99 of 1,230 segments failed in both, exactly the 99 with a
    vocabulary term, each `HTTP 400.`. The glossary went as a second `system` message, which Qwen3's chat template
    refuses, so terms were 0/232 and desc0 equalled desc300. The 1,131 others: numbers 0.999, length ratio 1.01,
    0.96 char similarity to LINDAT, 30 chars/s (LINDAT 20).
  * `ct2` 1.7B/9B: `CUBLAS_STATUS_NOT_SUPPORTED` on every segment; the job had fallen back to `module cuda/12.3`,
    whose cuBLAS predates Blackwell. The bake-off's guard stopped both after 10 identical errors and wrote nothing
    (exit 2). `warm()`'s 4-token probe had passed.
  * Samples: the same; the LINDAT part never ran (the stage stopped at the ct2 failure).
  * Qwen3.8-27B and -FP8: `license: apache-2.0` on the model card.
* **Fixes:**
  * `LLMTranslator._build_messages`: one system message, instructions then glossary (new test);
  * `processors/http_retry.provider_message`: a refusal names what the server said (`error.message`, `detail`,
    or the body's start, 300 characters), for LINDAT too (tests);
  * `CT2Translator._probe`: 4 tokens of a record-sized Czech sentence built as a translation's (EuroLLM: the chat
    template and the end tokens); `NOT_SUPPORTED` names the Blackwell fix (cuBLAS ≥ 12.8, an Ampere/Hopper GPU, or
    `CT2_DEVICE=cpu`) (tests);
  * docs: `requirements-ct2.txt`, `docs/translation-backends.md` (the GPU note, the next steps).
* **T1c** (scripts re-delivered): the samples stage runs LINDAT first, so the missing
  `in-place_translated_files/xml/` is regenerated; `code_state` records the GPU's compute capability. Submitted in
  two parts: the LLM arms on dll-4gpu1, then `ct2` and the samples on an Ampere GPU.
* **Checks:** 1177 passed, 3 skipped; ruff clean.
* **Dev logs:** `{4}` (T1b, T1c).

  Files delivered in chat.

## 2026-10-19 (evening) — #4: the bake-off decided; v1.5.0-beta prepared; #46's sample folder
* **Jobs T1c (7147048) and T1d (7147059)**, translator `a048708` on the cluster, with R2c on `test` (`a32d5bf`):
  * LLM arms (Qwen3.8-27B bf16, RTX PRO 6000): 1,230 segments, 0 failed, terms 227/232 (desc0) and 226/232
    (desc300), numbers 0.997, 0.944 similarity to LINDAT, 57 chars/s. Descriptions change 20 of 1,230 outputs.
  * `ct2` first landed on a Quadro P5000 (Pascal: no `int8_float16`) and refused at start; on the RTX A4000:
    EuroLLM-9B 96 failed (89 of them ALTO blocks of at most 10 characters), terms 157/230, 49 chars/s; 1.7B 584
    failed. The job now picks the compute type the GPU offers and stages each sample set until its run succeeds.
  * LINDAT (T1, 18 October): 0 failed, 229/232, 20 chars/s.
* **Decision** (`docs/translation-backends.md`): `lindat` stays the default; `openai_compatible` with Qwen3.8-27B
  self-hosted is the alternative (Apache-2.0: new `qwen3_8` component); EuroLLM is not recommended; descriptions
  off; `VOCABULARY_PATH` unset by default. The result table is in `eval/results/issue4_bakeoff_2610/` (all five arms).
* **Samples** (pushed as `355c709`): both AMČR replace folders regenerated with the curated vocabulary (LINDAT
  `261019-101714`, 37 `ok`; `ct2` `261019-101905`); `data_samples/README.md` follows. #46's folder is the
  production shape again. A failed sample run copied into `test` (`a048708`) had emptied the `ct2` logs; T1d's set
  replaced them. Four stale paradata files are to be removed.
* **v1.5.0-beta** prepared: `para_config.txt`, `CITATION.cff`, the spec (version only; compatible with
  v1.4.0-beta), the CONTRIBUTING row; a Known limits section in `service/README.md` (atrium-project#77 B).
  Immutable releases were switched on here the same day (atrium-project#72, @stranak), so v1.5.0-beta is this
  repository's first immutable release; v1.4.0-beta stays mutable.
* **Checks:** 1,177 passed, 3 skipped; ruff clean; `check_version` agrees.
* **Dev logs:** `{4,46}`.

  Files delivered in chat.

## 2026-10-19 (late) — Two doc statements corrected after the release
* `docs/translation-backends.md` Recommendation: Qwen3.8-27B "comes close to" LINDAT (terms 227 against 229 of
  232), not "level with" it.
* `README.md` (§ the service's replace example): the service applies a vocabulary when `VOCABULARY_PATH` is set
  (`v1.5.0-beta`); the sentence still said it never does.
* Docs only, no release. **Checks:** 1,177 passed, 3 skipped.

## 2026-10-21 — FastText in the image at a pinned revision; the vocabulary pin; #46's stale paradata
* **atrium-project#77 A.3:** `processors/identifier.py` reads `LANG_ID_MODEL_PATH`; without it, it downloads
  `facebook/fasttext-language-identification` at revision `3af127d…`, not at `main`. The `Dockerfile` downloads that
  file at build time into `/opt/models/fasttext-lid.bin`, checks its size and sha256, and sets
  `LANG_ID_MODEL_PATH`. `.env.example` and `service/README.md` (the runbook sections) say so. 3 tests in
  `tests/test_identifier.py`.
* **atrium-project#82 C.3:** `tests/test_vocabulary_pin.py` pins the bundled vocabulary to keyword-extract's
  `v1.3.0-beta` asset (owner, release, asset and CSV sha256) and checks the README cites it. keyword-extract has
  `v1.4.0-beta` since: newer upstream is advice, not a defect.
* **#46:** the four paradata files of earlier sample runs are removed from `data_samples/`.
* **Checks:** 1,175 passed on Python 3.11. The image was not built (no Docker in this session).

---

## 2026-10-21 (round 2) — #46's paradata again; the agent-skill branch (atrium-project#77 C)
* The four stale paradata files of the previous entry are still on `test`; deleted again (listed in chat).
* **The agent-skill branch:** the client retries a 502 only when it is not final and exits 1 on a usage error;
  `scripts/server.sh` waits for `/ready`; `SKILL.md` says which 502 is retried; `service/README.md` is this repo's
  runbook (the tests pointed at `test`, hub paths as links). **Checks:** skill-validate steps 1–4a; drift check
  aligned. Delivered as `atrium-translator-agent-skill.zip`, not pushed.

*Timeline index refreshed 2026-09-28 (2026-09-27/28 entries, header); 2026-09-26 (AMČR baseline entry and header); earlier 2026-09-13 against live `test` HEAD. Entries through 2026-09-07 were verified against the
`CONTRIBUTING.md` changelog table and open-issue state via the GitHub API. Nothing removed from the issue itself
(per hub #29); this file is a derived reading aid in `agent_dev_logs/`.*
## 2026-10-21 (round 3) — The skill branch carries the vocabulary; #52's pair removed
* **The agent-skill branch carries what the image carries** (atrium-project#77): `data_samples/vocabulary.csv`
  (the runbook's "bundled" vocabulary) and `data_samples/my_documents/` with the README and LICENSE, 19 files; the
  sample outputs stay off, as in the image. The hub's `skill_ify.py` now follows `.dockerignore`.
* `plans/46.plan.md`: the four stale paradata files were removed on 10-21 (`c6f844d`). The closed #52's pair is
  removed.

## 2026-10-22 (round 4) — The daily LINDAT check (atrium-project#78); #46 to close
* **`lindat-daily.yml`** (new, its own concurrency group): every day `eval/lindat_probe.py` sends one Czech sentence
  24 times (12 fresh connections, 12 over one session) and fails on any bad reply; a scheduled failure opens or
  updates the lane's issue through the hub's `lane-failure-issue` action. It installs only `requests`.
* **`eval/lindat_probe.py`:** `--max-bad N` gives a failing exit (without it the probe only reports, as before);
  `content_reason()` adds what the guard cannot check without the languages: every number kept, not the source
  repeated, no Czech-only letter left in the reply; `--text daily` is `DAILY_TEXT` ("Výzkum v roce 1932 odkryl 3 hroby
  a 120 střepů."). 8 new tests (19 in the file). LINDAT is unreachable from the sandbox, so a first live run is the
  user's.
* **#46:** motyc agrees to close once atrium-project#77 records AMČR's metadata acceptance test; the hub's acceptance
  runbook has it now. Dev logs `{46}` updated.
* **Also:** `scheduled-smoke.yml` uses the lane notifier (atrium-project#81); `atrium_vocab.py` and its tests re-vendored
  (atrium-project#51).
* **Checks:** 1,197 passed, 3 skipped (Python 3.11); `workflow_lint.py` and actionlint clean.

## 2026-10-25 — The documentation on the skeleton, the hub's section folded back (atrium-project#79); #46 to close
* **Shared modules (hub re-vendor, atrium-project#13, #6, #79):** `atrium_rocrate.py` writes David Novák's
  correct ORCID (`0000-0001-6592-6291`) as a tool creator in every crate; `atrium_document.schema.json` describes
  `provenance.license*` as calculated from the components, not the output's licence (descriptions only, no
  `POST_FREEZE_CHANGES` entry); an `atrium_vocab.py` comment names page-classification's new categories page.
  `service/openapi.json` regenerated: description-only, and the `x-atrium-record-schema` digest.
* **`CITATION.cff`:** the ORCID corrected; each author's affiliation in its ROR name (Charles University;
  Czech Academy of Sciences, Institute of Archaeology, Prague). Authors unchanged until they confirm (#13).
* **atrium-project#81:** `release.yml` gains the `image` job (the hub's `docker-tool.reusable.yml` with this
  repository's `docker.yml` inputs and `release-gate: true`), the `simulate-probe-failure` dispatch input, and
  `images.json` in the release; `docker.yml` no longer runs on tags. It takes effect at the next tag, after
  digital-convert's dispatched demonstration. No version bump.
* **atrium-project#79:** README 1,230 → 164 lines on the hub's template; the rest, the hub's five
  `tools/translator/` pages and the backend evaluation moved into `docs/` (usage, configuration, how-it-works,
  development, reference/, evaluation/, decisions/); `docs/translation-backends.md` stays as a pointer, since
  code, config and samples name it. Map: the hub's `plans/79.translator_relocation_map.md`. The licence text
  follows #6 (a calculated summary, not the translation's licence). CONTRIBUTING: plain headings, the release
  arcs from the hub's changelog, the table's rows and columns as before.
* **#46:** the closing comment is drafted: AMČR's metadata run is in atrium-project#77's runbook.
* **Checks:** 1,189 passed, 3 skipped (a `fasttext` stand-in, which does not build in the sandbox); docs_check,
  runbook_check OK.

## 2026-10-25 (evening) — CONTRIBUTING links the two checklists; the documentation check in CI (atrium-project#79, #81)
* **CONTRIBUTING (atrium-project#79, #81):** the "Repository Documentation Management" section links the
  hub's documentation style guide and `ci_policy.md#changing-ci`, the questions a new or changed CI check
  answers, as the hub's CONTRIBUTING template does. Nothing else in the file changed.
* **The documentation check in CI (atrium-project#79 E):** Workflow Policy Lint runs the hub's
  `tools/docs_check.py` over this repository, advisory until the newcomer review, from the pin to the hub commit
  that carries it (atrium-project#72 step B). It passes today.
* **Quick start:** every endpoint, field, flag and sample file it shows exists at `v1.5.0-beta`, the release it
  names (a static check; running it needs Docker and the Hugging Face Hub or LINDAT).
* **atrium-project#81:** the release gate gets one clean dry run (`release.yml` dispatched on `test`)
  before the next tag.
* **#46** closed on 10-25 (AMČR's metadata run is an acceptance test of atrium-project#77's runbook);
  with #4 (10-19) and #52 (10-13) closed, the repository has no open issue.

## 2026-10-25 (night) — The hub's reusables by commit (atrium-project#72)
* **Hub by commit (atrium-project#72 E.4):** every hub reusable caller (8) and hub-action step (2) runs at
  `@18f06680dfb6…  # v1`; `para-drift` and `workflow-lint` read the hub at the same `hub-ref`, and the lint has
  `require-sha-pins: true`, so a caller or action left at `@v1` fails it. A hub change reaches this repository only
  through a pin move (`scripts/pin_hub_reusables.py` in the hub).
* **The documentation check (atrium-project#79 E)** comes with this hub commit: Workflow Policy Lint now runs
  `docs_check.py` over this repository, advisory.
* **#46:** its export left `issues/` with the closing (the maintainer's refresh); the digest and plan are marked
  closed and stay, because `utils.py`, `tests/test_output_mode.py` and `docs/decisions/history.md` cite the digest.
* **`docs/decisions/history.md`:** its link to `agent_dev_logs/issues/` broke when that folder emptied (git keeps no
  empty folder), which `docs_check` reported; it now says the exports cover open issues and links the closed ones on
  GitHub.

## 2026-10-26 — Triage (atrium-project): two vocabulary tests that never ran
* `tests/test_vocab_and_paradata.py`: its two vocabulary-loader tests looked for a loader in `load_vocab.py`, which
  harvests and writes the CSV but loads none, so both skipped on every run ("No vocabulary CSV loader helper
  exposed"). They now call `processors/vocab.py:load_vocabulary`, the loader the translator uses, and a missing
  loader fails them instead of skipping (atrium-project#81: no silent skip). Both pass: the header row, a duplicate
  and a row without a comma are handled.
* **Checks:** the file: 4 passed, 0 skipped (was 2 passed, 2 skipped); ruff clean. The other modules need `fasttext`,
  which this environment lacks; CI runs them in the image.

## 2026-10-27 — v1.6.0-beta: the command line and the service read and return alike (atrium-project#72)
* **One decision, two callers:** `utils.xml_kind` reads the root element with the hardened parser (`alto` or
  `metadata`; not well-formed is a `ValueError`). `/translate` uses it when `is_alto` is not sent — unset meant
  ALTO, so an AMČR record sent without the field came back 200 and untranslated (the silent case of #46, still open
  for this one field). The CLI uses it when no `--alto`, `--xpaths` or `--formats` is on the command line; a named
  mode wins, and a file whose root disagrees gets a warning. The test that pins metadata mode for an explicitly
  named ALTO file stays valid: it is about file selection, and `--xpaths --formats xml` name the mode.
* **Shared:** `main.translated_filename` (the service had its own copy) and `main.build_run_config` (the service
  built its own paradata dict, with fewer keys); `_build_paradata_config` is the CLI's thin wrapper. Both records
  now carry the same keys (pinned).
* **Service, opt-in (additive):** `fast_align`; `include_record` (a record without a baseline — the CLI writes one
  always; this endpoint wrote it and discarded it); `include_log` (`log_csv`, or a `text/csv` part, which also makes
  the answer multipart); `XSD_PATH` (a local schema compiled at startup, strict like `VOCABULARY_PATH`) with
  `xsd_strict`/`XSD_STRICT`, `xsd_valid`/`xsd_errors` and the `X-Atrium-Xsd-Valid` header; `/info` `xsd`;
  `document_json_schema_error` for an inherited invalid record; 422 `malformed_xml` (detection only) and
  `xsd_validation_failed`. The spec grows by these fields only.
* **CLI defects:** `-o page.xml` with one input was created as a directory; a `.txt` inside a folder was parsed as
  XML; in a batch, one `--document-json` re-keyed every record and one `--document-json-out` was overwritten per
  document (both are directories in a batch now; a file is exit 1).
* **Changed test:** `test_cli_exit_codes.py::test_no_mode_flag_is_a_usage_error` pinned the old rule; replaced by
  an explicit-metadata-without-targets usage error and a no-flag record-without-targets failed document.
* **Kept apart, documented** (`docs/usage.md` "The command line and the service"): directories and URL lists (CLI);
  backend, vocabulary and XPaths per deployment (service); XSD from a URL (CLI) vs a local file (service); paradata
  file vs `CreateAction`.
* **Docs:** README (inputs, the service paragraph, no decorative emoji), usage (who decides the mode, the CLI fixes,
  the comparison table), reference/cli and outputs, configuration, the service runbook (fields, response, errors,
  `XSD_PATH`, known limits), `.env.example`.
* **Release:** v1.6.0-beta in `CITATION.cff` (2026-10-27), `para_config.txt`, the regenerated spec, the docs' examples.
  The `CITATION.cff` schema reference is corrected as in the other five tools (atrium-project#13): version 1.0,
  2026-09-25 (`doc-schema-v1`), the hub's eight authors; it said 2.0, 2026-10-26, with three.
* **Checks:** 1219 passed, 1 skipped (Python 3.11 with fasttext, as CI); the new parity test 19/19; ruff and format
  clean; `check_version.py`, `docs_check.py` OK.

## 2026-10-28 — v1.6.1-beta: the release job installs with the images' Python (atrium-project#72)

* **What failed:** the v1.6.0-beta tag published both images (`1.6.0-beta`, tests and probes green), but
  `create-release` stopped at "Verify the bundle actually runs" (run 40593506890): it ran `pip install` with the
  runner's own Python, 3.14 on `ubuntu-latest` by then, before the job's `setup-python` step. `fasttext-wheel`
  0.9.2 has wheels up to 3.12, so pip compiled it and the build failed (`uint64_t` undeclared in `src/args.cc`).
  v1.5.0-beta passed on 19 October with the runner's older Python.
* **Fix:** `setup-python` 3.11 (the Dockerfile's `python:3.11-slim`) moved above the bundle check; the spec check
  after it is unchanged.
* **Guard:** `tests/test_release_bundle.py::test_the_bundle_is_installed_with_the_python_of_the_images` — every
  `pip install` step of `create-release` must follow a `setup-python` of the Dockerfile's version. It fails on the
  v1.6.0-beta workflow.
* **Release:** v1.6.1-beta (`CITATION.cff` 2026-10-28, `para_config.txt`, the spec's `info.version`, the docs'
  examples); CONTRIBUTING row. No code or API change: `service/openapi.json` differs only in its version.
* **Checks:** 1220 passed, 1 skipped (`test_ct2_backend.py`, no `ctranslate2`); `pip install --dry-run` of the
  bundle's two requirement files on Python 3.11 resolves 43 packages, all wheels; `atrium_openapi.py check`,
  `check_version.py --tag v1.6.1-beta`, `docs_check.py`, `runbook_check.py`, ruff OK.

## 2026-10-28 — Documentation review: no decorative emoji (atrium-project#79)

* `service/README.md`: the `HOST` warning takes the runbook template's `> **Note:**` form, and the slowest-request
  paragraph loses its emoji. Documentation only; it ships with v1.6.1-beta.

## 2026-10-28 — v1.7.0-beta: one behaviour from either entry point (atrium-project#72, #77)

* **How it was checked:** a scratch harness (not committed) ran `main.main()` and `POST /translate` on the same
  input with one stub backend and one stub language detector: an ALTO page named `.alto.xml` and `.xml`, an AMČR
  record with three fields; the mode detected and named; `cs` and `auto`; `replace` and `append`; `--fast-align`; a
  vocabulary; a seed record; no XSD, a passing, a failing and a strict one. 256 cases. Before the fixes every case
  differed in the paradata; after them, the XML, the log, the record and the paradata's keys and values are equal
  in all but the 32 strict-XSD cases (the CLI writes the XML and exits 3, the service answers 422: documented).
* **Service:** the paradata records `xsd_validation`, `vocabulary_protected_terms(_total)` and
  `lindat_degenerate_replies(_total)`, through `main.run_outcome_config`, the helper the CLI now uses too. A query
  boolean that cannot be read (`?is_alto=ture`) is a 422, as the same form value is; it meant the default, ALTO.
* **CLI:** `para_config.txt` is read beside `main.py`, as the service reads it; run from another folder, the paradata
  said version `unknown` and an UNKNOWN licence. `lang_id_languages` names the backend's languages once it is up
  (it said `backend-supported`). The record written beside every translation is counted (`json: 1`; it said 0
  without `--document-json`).
* **Docs:** `docs/usage.md`'s parity section is the one table of inputs and settings, each "the same" or why not.
  Corrected: `formats` in config.txt picks the files a scan takes and no longer turns ALTO mode on (usage,
  configuration, the CLI reference, config.txt); exit 1 is a *named* metadata mode without XPaths; the `--xsd`
  "batch image only" comment; the service README's "CLI `--vocab`" limit rows (and `tool_limits.py`); the `file` and
  `response_format` descriptions in the spec; how-it-works' routing step and provenance; the paradata keys.
* **Release:** v1.7.0-beta in `CITATION.cff`, `para_config.txt`, the regenerated spec, the docs' examples;
  CONTRIBUTING row.

## 2026-10-29 (evening) — v1.7.1-beta: the shared contract, the release trigger (atrium-project#72)

* **Shared modules** (re-vendored from the hub with `scripts/revendor_shared.sh`): `atrium_document.py` raises
  `InvalidRecordError` when a list block the merge adds rows to is not a list of objects, and
  `service/atrium_service.py` answers it with 422 `invalid_record` (atrium-project#72). The translator merges no list
  block, so its answers do not change; the spec's registry text names the case, as in every tool.
* **Release trigger:** `release.yml` runs on `v*` tags, as in the other five (atrium-project#81 A.3; it was `v*.*.*`).
  The version guard still refuses a tag that is not the version.
* **Docs:** `data_samples/README.md` calls the paradata's licence the run's calculated licence summary
  (atrium-project#6); the README's style-guide link is on `main`.
* **CI:** the hub's workflows are pinned to the commit that carries the modules (the maintainer's pin move; the Trivy
  database retry of `b07090f` is already in).
* **Release:** v1.7.1-beta in `CITATION.cff`, `para_config.txt`, the spec's version; CONTRIBUTING row; the version
  examples (`docs/usage.md`, `docs/reference/paradata.md`).
* **Checks:** 1217 passed, 1 skipped; pre-commit clean.

## 2026-11-02 — The calculated licence out of the docs (atrium-project#6)

* **`docs/reference/licences.md`:** no "summary" outcomes: "A default run" and "A run with only permissive
  components" list components; the candidate-backends table keeps each backend's licence and drops the summary
  columns. The `license` field and the `notes` sentence are named once, as an older field not to be used.
* **Also:** README, `docs/reference/{paradata,outputs}.md`, the runbook, `data_samples/README.md` and
  `docs/development.md`'s layout comment (motyc, 10-29). Dated records (evaluation, decisions, changelog) unchanged.
* **Checks:** 1225 passed, 1 skipped, as before.

## 2026-11-02 — atrium-project#79 phase F, tool round: the docs for each kind of reader

Documentation only; no code, test or configuration change.
* **F3:** `docs/development.md` § Working records is the one Markdown pointer into `agent_dev_logs/`; other pages cite
  the issue. CONTRIBUTING's documentation table follows the hub template.
* **F4:** the two opening paragraphs became one of 79 words; "Start here" is gone; the 2026-09-26 LINDAT incident date lives on `evaluation/lindat-replies.md`, which the limit links.
* **F5:** the runbook follows the template's order, with "At a glance" under Start and "Shutdown behaviour"; tracker
  shorthand and version history are out of its running text. "Quick start" is "Start", with "Deployment" folded in.
* **F6/F7:** task headings and a task list on `docs/usage.md`; "In short" on the two evaluation and three decision pages, with Decision · Status · Why · Consequence on `backend-choice` and `output-mode`; `lindat-replies` 26.0 → 16.6, `decisions/history` 25.5 → 15.0.
* **Map:** the hub's `agent_dev_logs/plans/79.F-relocation_map.md` § atrium-translator (every moved block, corrected facts,
  renamed anchors).
* **Checks:** `docs_check` and `runbook_check` pass; 1225 passed, 1 skipped, as at the head.

## 2026-11-03 — What the green CI runs on the 11-02 `test` head hid (atrium-project, CI audit)

* **uvicorn gets the configured log level:** `uvicorn.run(…, log_level=…)` in `service/api.py`. Under `LOG_LEVEL=WARNING` uvicorn still logged its start-up lines and the access log, and the hub's probe, which read only the service's own format, reported none.
* **fastText's load notice:** `processors/identifier.py` drops what fastText 0.9.2 prints to stderr on every `load_model()`; load errors still raise.
* **`requirements-test.txt`** pins `numpy>=1.26.4,<2.0` and `huggingface-hub==2.2.0` as `requirements.txt` does: fastText 0.9.2's `predict` fails on numpy 2, and the tests resolved 2.4.
* Pre-commit `ruff-check`; the weekly scan targets `-api`.
* **Checks:** 1225 passed, 1 skipped, as before, with the pinned numpy; no INFO line under `LOG_LEVEL=WARNING`.

## 2026-11-03 — v1.7.2-beta

* **Version:** v1.7.1-beta → v1.7.2-beta in `para_config.txt`, `CITATION.cff`, `service/openapi.json`, the version examples in `docs/usage.md` and `docs/reference/paradata.md`. `CITATION.cff` `date-released` 2026-11-03.
* **CONTRIBUTING.md:** the release row. It covers the 11-02 licence wording (atrium-project#6), the documentation
  round (#79) and the 11-03 CI fixes, with the hub's workflows pinned to `6a10787` (the pin sweep, committed
  before this one).

## 2026-11-03 (evening) — The hub pin moves again

* **Hub pin:** the callers move to the hub commit that turns the build cache off on tags (a tag run cannot read
  the `test` caches, and its export took minutes) and lists each CRITICAL and HIGH finding in the scan summary.
  No file of this repository changes otherwise.

## 2026-11-04 — v1.7.3-beta prepared: no licence asserted on a crate (atrium-project#6)

* **Shared modules (atrium-project#6, step 1 of the rights proposal; re-vendored from the hub, byte-identical):**
  * `atrium_rocrate.py`: a document or run crate's root `license` names `#no-licence-asserted`, a contextual
    entity that asserts nothing (the rights depend on the source and on AMČR's permission). The calculated
    licence is no longer exported as the crate's. A fragment carries no licence entity; `--wrap` gives its stub
    root `#no-licence-asserted`.
  * `atrium_document.py` and the schema: a record marks its calculated `provenance.license` with
    `provenance.license_basis: "calculated"` (declared, optional, `calculated` only; registered in
    `tests/test_schema_freeze.py`). `service/openapi.json` carries the new record schema.
  * `para_licenses.py`: the notes list the components and say that no output licence is asserted; the
    "Effective output license is X, the most restrictive among N" sentence is gone.
  * Tests: `tests/test_atrium_rocrate.py`, `tests/test_document_originators.py`, `tests/test_schema_freeze.py`.
* **Docs:** `docs/reference/licences.md` and `docs/reference/paradata.md` no longer say the notes read "Effective output license".
* **Version v1.7.3-beta** (prepared, not tagged): `para_config.txt`, `CITATION.cff` (`date-released` 2026-11-04), `service/openapi.json`, the version examples in `docs/usage.md`, `docs/reference/paradata.md`; the `CONTRIBUTING.md` row.
* **Yours:** push the hub first and move `v1` to it; then, in this repository, run
  `python3 scripts/pin_hub_reusables.py --sha <that commit>` from the hub so the pins and these copies land in one
  commit (para-drift compares them with the hub at the pin); then tag.
* **Checks:** the suite on Python 3.11 with `requirements-test.txt` (the release lane, no torch): 1234 passed, 1 skipped; `tests/test_openapi_contract.py` 12 of 12 against the app; `check_version.py --tag` agrees; the shared selftests pass; ruff clean.

## 2026-11-04 (after the push) — v1.7.3-beta: the release run failed on Trivy's download

* **Release Bundle 41809705322** (tag `v1.7.3-beta` at `31cd016`) failed in `image / build-and-push (api)`. Trivy's
  own download exited 6 (the host was not resolved) on the report-only scan, and again on its retry one second
  later. The api image was pushed but not promoted to `1.7.3-beta`/`latest`, and no GitHub Release was created. The
  base job installed the same Trivy 13 s later, and its tags were promoted.
* **To publish:** re-run the failed jobs of 41809705322.
* **Hub hardening (atrium-project#81):** a pause before that retry, reaching this repository at its next pin sweep.
* Every push run on `31cd016` (`test` and `master`) is green, para-drift included.

## 2026-11-04 (later) — v1.7.4-beta prepared: v1.7.3-beta released under the next number

* **Why:** v1.7.3-beta was tagged but not released: Trivy's own download exited 6 twice in `build-and-push (api)` (run 41809705322). The maintainer's decision: release the same code as v1.7.4-beta
  rather than repair the v1.7.3-beta tag (the `v*` ruleset lets only an admin move or delete it).
* **Version v1.7.4-beta** (prepared, not tagged): `para_config.txt`, `CITATION.cff`, `service/openapi.json` (version only), `docs/usage.md`, `docs/reference/paradata.md`; the `CONTRIBUTING.md` row. No code changes against v1.7.3-beta.
* **Hub:** the CVE gate now runs once more after a 30 s pause, and the report-only scan's retry waits 30 s
  (atrium-project#81). Both reach this repository with the pin sweep committed with this version.
* **Yours:** push the hub and move `v1`; here, `python3 scripts/pin_hub_reusables.py --sha <v1>` from the hub, committed
  with these files; push `test`; then push the tag `v1.7.4-beta` on its own.

## 2026-11-04 (afternoon) — The pilot release out; records and comments aligned

* **Released:** v1.7.5-beta (11:23Z, `17e2832`), the pilot release (atrium-project#77). v1.7.4-beta's tag push started no run; the dispatched dry run on it (41818655606) was green and published nothing, as designed. CodeQL 41819773270 on `master` failed while uploading (incremental analysis, disk space); the same commit passed on `test`; re-run it.
* **Fixes:** `docs/usage.md` and `docs/reference/paradata.md` give 1.7.5 as the example; CONTRIBUTING's `.5` row gives each skipped tag its own cause, and the `.3` row says it was not released; a comment in `processors/translator.py` says "calculated licence label".
* **Records:** the header names the pilot release.

## 2026-11-05 — v1.7.6-beta prepared: the batch image starts Galaxy's job script (atrium-project#66)

* **Why:** Galaxy starts a tool's container as `docker run … IMAGE /bin/sh tool_script.sh` in the job's working
  directory. `ENTRYPOINT ["python", "main.py"]` made `/bin/sh` the input path (exit 2), and `main.py` resolved
  against that working directory. The translator's Galaxy wrapper (hub `galaxy/tools/atrium_translator/`) pins this
  release.
* **Change:** a tracked `entrypoint.py`, modelled on page-classification's: arguments go to `/app/main.py`; a first
  argument that names `sh`, `bash`, `dash`, `python` or `python3` runs as given. Only those run, so an executable
  input file is still translated. `Dockerfile` `ENTRYPOINT ["python", "/app/entrypoint.py"]`, CMD unchanged; the hub's
  E2E Stage 3 (a positional ALTO path) runs as before. `tests/test_container_entrypoint.py` (9 tests).
* **Version v1.7.6-beta** (prepared, not tagged): `para_config.txt`, `CITATION.cff`, `service/openapi.json`,
  `docs/usage.md` (plus a paragraph on the entry point), `docs/reference/paradata.md`; the `CONTRIBUTING.md` row.
* **Yours:** push `test`; then the tag `v1.7.6-beta` on its own. The Galaxy wrapper's tests need its image.

## 2026-11-06 — v1.7.7-beta prepared: v1.7.6-beta's tag on the wrong commit; the shared entry point (atrium-project#66)

* **What happened:** K4TEL pushed `test` at `cb68c39` (the 1.7.6 bump and `entrypoint.py`) at 20:29:17 on 11-05 and
  the tag `v1.7.6-beta` a second later, but the tag points at `5b25f83`, the commit before: it was created before the
  bump was committed. Release Bundle 42103826703 stopped at the version gate (tag 1.7.6, CITATION 1.7.5), as designed;
  nothing was published. A release tag is not moved (hub `release_trust.md`), so the next patch version carries it.
* **Change:** `entrypoint.py` and `tests/test_container_entrypoint.py` are removed; the ENTRYPOINT is the hub-canonical
  `container_entrypoint.py` given `/app/main.py` (same behaviour: interpreters run, everything else goes to main.py).
  `tests/test_batch_entrypoint.py` pins the `base` stage; `ruff.toml` excludes the two vendored files.
* **Version v1.7.7-beta** (prepared, not tagged): the version files, the `docs/usage.md` table and paragraph; the
  `CONTRIBUTING.md` rows (`v1.7.6-beta`: tagged, not released).
* **The hub's Galaxy wrapper** moves its pin to `1.7.7-beta`.
* **Recovery for a tag push that starts no run** (`v1.7.4-beta`): *Actions → Release Bundle → Run workflow* on the tag,
  or `gh workflow run release.yml --ref <tag>`; every publish condition reads `refs/tags/v`, so that run is the release.
* **Yours:** push the hub commit with `container_entrypoint.py` and move `v1`; here, `python3 ../atrium-project/scripts/pin_hub_reusables.py --sha <v1>` committed with these files (para-drift checks the copy only at a pin that has it); push `test`; then `python3 ../atrium-project/scripts/tag_release.py v1.7.7-beta`, which tags the pushed HEAD only and pushes that one tag.

## 2026-11-06 (afternoon) — v1.7.8-beta prepared: v1.7.7-beta tagged before its fix (atrium-project#66)

* **What happened:** the tag `v1.7.7-beta` (10:08Z) is on `ec694d3`, where Docker Build & Push 42200410246 had failed
  at 10:05: `entrypoint.py` and `tests/test_container_entrypoint.py` were still in the tree (applying files cannot
  delete), and that test expects the old ENTRYPOINT. Release Bundle 42200410454 stopped in `image / test`; nothing was
  published. The fix `5097da9` (the two files removed) is green.
* **Version v1.7.8-beta** (prepared, not tagged): the version files, `docs/usage.md` and `docs/reference/paradata.md`;
  the `CONTRIBUTING.md` rows (`v1.7.6-beta` and `v1.7.7-beta`: tagged, not released). No code change since `5097da9`.
* **The hub's tag helper** now refuses a HEAD whose CI failed or is still running (with `gh`), which is what would
  have stopped `v1.7.7-beta`. The hub's Galaxy wrapper moves its pin to `1.7.8-beta`.
* **Yours:** push `test`; once its runs are green, `python3 ../atrium-project/scripts/tag_release.py v1.7.8-beta`.

## 2026-11-08 — review round 3: the target language in the CLI-and-service table

* **Read:** `test` at `d6bfbc2`.
* **Change:** `docs/usage.md`, "The command line and the service": the missing target-language row. The command line
  takes `--target_lang`, else config.txt `target_lang`, else `en` (`main.py`); the service takes `target_lang`, a form
  field or query parameter, else `en` (`service/api.py`). Both default to `en`; only the command line's default can be
  changed. No code or version change.
* **Checked:** the hub's `docs_check.py`; the test suite.
* **Yours:** push with the hub re-pin (committed locally); nothing to tag for this alone.

## 2026-11-11 — The output contract: the metadata-en job, this repository's part of doc-schema-v2 (atrium-project, issue to be opened)

* **Asked (K4TEL):** carry the meeting of 11 November (ARÚP's output contract) into this repository's logs: its
  slice of the consolidated record and paradata change. Anchor: [meeting digest](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/digests/project_state_1111.md)
  · [hub plan](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Decided in session:** plans only this round; the schema issue is not opened yet (placeholder name
  `doc-schema-v2`); `categ` is ocr-postprocess's only (digital-convert's verdicts become `decode` markers), which
  this tool does not read.
* **Found:**
  * the service loads the XPath list once at startup from `AMCR_FIELDS_PATH` (`service/api.py:332`, `:472`); the
    CLI takes `--xpaths` (`main.py:453`) or config `fields =` (`main.py:563-564`);
  * the record gets a `translations` block with undeclared fields (`utils.py:976-990`, `:1876-1890`) and
    `derived_from.translated_xml` (`main.py:778`);
  * two `skipped` notes fail the job under D13: a segment kept as source (`utils.py:809-817`) and a UDPipe timeout
    that leaves a chunk's terms unprotected (`processors/lemmatizer.py:204-210`);
  * `docs/reference/paradata.md:79-89` shows a calculated `effective_license`; the README and user docs place ALTO
    translation in the pipeline (`README.md:98-103`, `docs/how-it-works.md:58-65`, `docs/usage.md:397-420`);
  * scheduled workflows: `lindat-daily.yml` and `scheduled-smoke.yml` (daily; atrium-project#81), `codeql.yml` and
    `security.yml` (security, kept);
  * the titles of the closed #4 and #52 digests still said `open`.
* **Written here (not pushed):**
  * **`plans/doc-schema-v2.plan.md`** (new): this repository's slice: the job, six tasks with code locations, its
    paradata, what it depends on, the superseded statements in closed issues' files (listed, not edited);
  * **`digests/4.digest.md`, `digests/52.digest.md`:** the title tag `open` → `closed`, nothing else;
  * **`DEVLOG.md`:** the header names the starting set of the pilot phase.
* **Not posted:** nothing on GitHub; none of the hub's questions Q1–Q7 is this repository's.
* Plans only; no code changed. Files delivered as full files.

## 2026-11-12 — atrium-project#84: the field list per request, no default (D34)

* **Asked (K4TEL):** align the logs with ARÚP's output contract of 12 November (the .docx of that day, replacing the
  meeting document of 10 November) and with David Novák's comments of 11-12 (atrium-project#84 opened, #13, #16,
  #78); `test` fetched first (all seven working branches = `test`).
  Anchor: contract digest · [hub plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Decided in session:** the tool slices are named `plans/84.plan.md`; the translator keeps `amcr-fields.txt` as a
  documented example that nothing loads (no default list, D34); the hub's #84 plan carries a reply draft agreeing on
  points 1 and 2.
* **Found:** the service's 422 for a metadata request without targets exists (`service/api.py:791-800`) but is keyed
  to the startup list (`AMCR_FIELDS_PATH`, 332, 472); the CLI falls back to `fields = amcr-fields.txt`
  (`config.txt:34`, `main.py:563-564`); the release copies `amcr-fields.txt` into `dist/` (`release.yml:161`).
* **Written here (not pushed):**
  * **`plans/84.plan.md`** (was `plans/doc-schema-v2.plan.md`): the 11-12 section — the list per request, refusal
    without one, `fields =` and `AMCR_FIELDS_PATH` gone, `amcr-fields.txt` an example only; D35, D36; #16 leaves this
    repository's samples to the meeting;
  * **`DEVLOG.md`:** the header and this entry.
* **Not posted:** nothing on GitHub; questions stay on the hub's list for the next meeting.
* Plans only; no code changed. Files delivered as full files.

## 2026-11-13 — atrium-project#84 round 2: the field list per request (D34)

* **Asked (K4TEL):** adapt the tool repositories to the hub side of doc-schema-v2, on the re-vendored shared
  modules; every new or edited file delivered, the vendored ones excepted. Decided: adapt plus the tasks that need
  no docproc answer from ARÚP; windows as `split`, prompt budgets as `sampled`, every other cut fails (D13).
* **Done (local branch, delivered as an archive):** the field list per request, required in metadata mode; nothing written into the record; D13 for kept-as-source segments and UDPipe timeouts; paradata names `metadata` and `metadata-en`; full-text and ALTO translation no longer presented as pipeline work.
* **Checked:** the full test suite; ruff; the regenerated spec against its contract test.
* **Detail and what is deferred:** `plans/doc-schema-v2.plan.md`, "Status — round 2". Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Not posted; not pushed.**
* **Merged 11-14** as #60 (`6bce29d`).

## 2026-11-13 — atrium-project#84 round 4: the push checked; #78

* **Asked (K4TEL):** fetch the pushed branches and the comments since 12 November, and bring the logs up to them.
* **Found:** the push of 11-13 on `test` lacks the addendum's re-vendored shared files; with them the suite passes (1160, offline lane).
* **Written here (not pushed):** `plans/doc-schema-v2.plan.md` (the round-1 text in place of the 11-11 one, the round-2 status, the push, atrium-project#78 → the hub's Q14). This file: the round-2 entry of 11-13 and this one.
* **Detail:** `plans/doc-schema-v2.plan.md`, "Status — round 2"; hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Not posted; not pushed.**
* **Merged 11-14** as #60 (`6bce29d`).

## 2026-11-14 — atrium-project#84 round 5: the PR's checks

* **Asked (K4TEL):** check the doc-schema-v2 PRs and fix their problems.
* **Found:** [atrium-translator#60](https://github.com/ufal/atrium-translator/pull/60) fails drift (the hub pin at `v1`) and api-contract (record major 1.0 → 2.0, no major version yet).
* **Written here (not pushed):** the re-vendored `atrium_rocrate.py` and `tests/test_atrium_rocrate.py` (`#no-licence-asserted` on the crate root again); `plans/doc-schema-v2.plan.md`, "Status — PR".
* **Checked:** the full suite (offline lane), 1162 passed.
* **Next:** the pin commit after the hub's PR merges; the major version at the release. Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — PRs".
* **Not posted; not pushed.**
* **Merged 11-14** as #60 (`6bce29d`).

## 2026-11-14 (afternoon) — atrium-project#84 round 6: the rest of this repository's part

* **Asked (K4TEL):** complete the doc-schema-v2 update in every repository.
* **Done (local, not pushed):** `atrium_document.py`, its schema and `tests/test_document_originators.py` re-vendored: rows may carry `lines[].unit: "block"` (rule 5, written by ocr-postprocess only), and `quality_summary.lines` counts them as `block_units`. `v2.0.0-beta` as the unreleased version: `para_config.txt`, `CITATION.cff`, `service/openapi.json` (re-exported) and a CONTRIBUTING.md row marked Unreleased; api-contract passes with it; `docs/usage.md`: its contents list linked the removed section "As one stage of the pipeline"; it now links "With a document record".
* **Checked:** the full suite, 1163 (offline lane) passed; the spec export; `compare` against the latest release: compatible at v2.0.0-beta.
* **Next:** the hub's second PR for #84, then the pins; then this PR. Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — round 6".
* **Not posted; not pushed.**
* **Merged 11-14** as #60 (`6bce29d`).

## 2026-11-16 — #61: `amcr-fields.example.txt`, a template, not AMČR's field list

* **Asked (K4TEL, after the meeting of 11 November):** make clear that the repository's XPath file is a template
  example, not AMČR's list (D34; AMČR's list is aiscr-webamcr#3570). Decided in session: rename it.
* **Opened:** #61 (K4TEL, 14:41 UTC; `documentation`, Q1-27 [WP4]).
* **Done (local, commit `9e9b409`, not pushed):** `amcr-fields.txt` → `amcr-fields.example.txt` with a `#` header;
  every reference renamed; the image commands mount the job's list instead of naming a file the image lacks.
* **Checked:** ruff clean; the fast suite, 1163 passed, 4 skipped; both parsers read the ten XPaths.
* **Logs:** `digests/61.digest.md`, `plans/61.plan.md` (drafted as `new-amcr-fields-example.*`).
* **Next:** one PR into `test`. The hub's translator pages go with atrium-project#84 (subtask E).
* **Not posted; not pushed.**
* **Merged 11-16** as #62 (`e7905e4`).

## 2026-11-16 (evening) — #61 merged into `test`; the hub's side merged

* **Asked (K4TEL):** fetch the `test` heads of this repository and the hub, check everything against #61 and its
  logs, draft the next comment.
* **Found (fetched `test`: here `e7905e4`, the hub `68e8aad`):** #62 squash-merged 15:32 UTC ("Closes #61."; 12 checks
  green, 5 skipped as on every PR); every file as prepared but for table padding in `CONTRIBUTING.md`,
  `service/README.md` and `docs/reference/cli.md`; `amcr-fields.txt` gone. The hub's side, ufal/atrium-project#90
  (Galaxy wrapper `1.7.8-beta+galaxy1` with the XPath list a required input; the translator's pages), merged 15:50 UTC.
  The default branch is `master`, so #61 closes when `test` is merged into it.
* **Written here (not pushed):** `digests/61.digest.md`, `plans/61.plan.md` (merged; the Galaxy question answered;
  left: `master`, a release-notes line); this entry. A comment for #61 drafted, not posted.
* **On `test` 11-16** as `fb03ce0` (direct push, no PR); this entry was dropped from the file by #63 and restored on
  11-19 from `fb03ce0`. The comment was posted at 16:31.

## 2026-11-16 (night) — atrium-project#84 round 8: the meeting's follow-ups

* **Asked (K4TEL):** the follow-ups of #84 that the meeting decided and need no outside answer; per-repository archives.
* **Written here (not pushed):** re-vendored shared modules and the re-exported spec only. 1163 passed (fast lane).
* **Detail:** `plans/doc-schema-v2.plan.md`, "Status — the meeting's follow-ups"; hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — round 8 (implemented)".
* **Not posted; not pushed.**
* **Merged 11-16** as #63 (`2a2fea7`).

## 2026-11-19 — #64: `ctranslate2` raised (dependabot)

* **Merged 11-19** as #64 (`3b966c5`): `requirements-ct2.txt` only, one line.

## 2026-11-19 (round) — the threads since 16 November, Ronald's answers, the pilot dates

* **Asked (K4TEL):** the log round of 11-19: `test` heads, open issues' threads and the ARÚP issues they link.
* **Fetched:** `test` = `master` = `3b966c5`; the hub `a7e440b`, `v1` = `02cbd01`.
* **Found:**
  * #61: K4TEL's comment of 11-16 16:31 ("This issue can be closed") is posted; `master` = `test`, but #62 went into
    `test`, so its "Closes #61" did not act: the close is motyc's.
  * This file had lost its 11-16 (evening) entry: `fb03ce0` added it, #63's merge dropped it. Restored above.
  * aiscr-webamcr#3570: no XPath list yet; criterion 3 still names a "translation licence" (D2): a meeting question.
  * `scheduled-smoke.yml` (daily) is dropped under the agreement of 11-12; `lindat-daily.yml` (daily, LINDAT
    monitoring from atrium-project#78) is asked first (atrium-project#40).
* **Written here:** the export of #61; `digests/61.digest.md`, `plans/61.plan.md`; `plans/doc-schema-v2.plan.md`
  ("Status — 11-19"); the hub links `doc-schema-v2.*` → `84.*`; `Merged` lines on the entries of 11-13 to 11-16; the
  restored entry; the #64 entry; this header. Removed: the pairs of #4 and #52 (closed; nothing outside the logs cites
  them).
* **Next:** #61 closed by motyc; its release-notes line with the batch (atrium-project#77).
* Logs only; no code changed. Files delivered as full files.

## 2026-11-22 — atrium-project#79: documentation and CI triggers, merged as #65

* **Merged 11-22** as #65 (`a064ac4`), squash: this repository's documentation round for atrium-project#79 and the CI
  trigger change of atrium-project#40. Its last commit re-pinned the hub reusables to `fbffe25` (`v1`, the merge of
  atrium-project#93), so Workflow Policy Lint now refuses a branch push and a schedule outside `codeql` and
  `security`.
* **Checked after the merge:** the merged pull request's `docker.yml` run (its `closed` event) passed on the new
  reusable and published `atrium-translator-api:test` from the merge commit (`sha256:f84d2ed4…`, revision `a064ac4`).
  `docs_check.py` and `runbook_check.py` pass on `test`.
* **Not yet in effect:** GitHub reads `schedule:` and `dependabot.yml` from the default branch, `master`, which still
  has the old workflows: `scheduled-smoke.yml` and `lindat-daily.yml` keep their schedules there, and Dependabot its
  version updates, until `test` is merged into it with the 2.0.0-beta release batch (atrium-project#77).
* **Follow-ups the PR left:** a command-line usage error still writes a paradata file marked `completed`, with nothing
  in it; the batch paradata `config` holds local paths; a UDPipe error answer or a refused connection leaves
  vocabulary terms unprotected instead of failing; the committed samples predate record schema 2.0; the `agent-skill`
  branch's client needs the field list.
* **Written here (not pushed):** the `eval/lindat_probe.py` docstring and one comment: the LINDAT check runs when
  someone dispatches it ("LINDAT check (manual)") and opens no issue. No code changed; `tests/test_lindat_probe.py` 19
  passed, ruff clean. The test file's section comment still says "The daily check".
* **Detail:** hub [plan of #79](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/79.plan.md),
  "Where it stands — 2026-11-22";
  [plan of #40](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/40.plan.md).
* **Not posted; not pushed.**

## 2026-11-24 → 2026-11-25 — v2.0.0-beta release prep (#66), the ct2 fix, the samples

* **PR #66** (`v2-beta-prep` → `test`, head `97e03e5`): a usage error found after a run has started leaves paradata
  that say `failed`; a UDPipe error answer or refused connection fails the document; `CITATION.cff` dated
  2026-11-26; the pre-2.0 records and paradata removed.
* **The ct2 EuroLLM path** (`869bc26`): a one-line source stops at the end of its line, and a reply that is only
  the prompt's echoed `Czech: …` line is continued once from it. EuroLLM-1.7B ran on past short fields
  (`zlomky`), which failed the job since an untranslated field does. The first ct2 sample commit (`517dc6f`, a
  failed run that also re-added 1.x records) was reverted (`9baf3bb`).
* **Samples:** `in-place_translated_files/xml` (LINDAT, runner `f52faa1`) and `ct2_translated_files/xml` (EuroLLM-1.7B,
  `int8_float16`, runner `e8abb55`), each 15 of 15 with paradata 3.0, every field translated.
* **Checked 11-25:** the XML is well-formed, logs and outputs pair up, no field text in the paradata, no records.
  CI green.
* **Open:** batch paradata `config` holds the paths it was given (asked on [#84](https://github.com/ufal/atrium-project/issues/84)).
* Logs only; not pushed.

## 2026-11-27 — atrium-project#84: the non-A options prepared (ARÚP's answers pending)

* **1b, 2b:** `build_run_config` through `name_only` (URLs kept); `vocabulary_sha256` → `vocabulary_sha512` (`_file_sha512`; the service hashes the resolved vocabulary at startup). The 11-25 open item is prepared.
* **Checked:** 1182 passed (1180 at baseline); a parity test runs the real CLI and the service; openapi regenerated. The committed sample paradata still carry paths and the SHA-256 until the samples are regenerated.
* **Shared:** the re-vendored `atrium_paradata.py` (`name_only`, `start --config-name`, `RENDERED_PDF_DISTRIBUTION`), `atrium_document.schema.json` (H3 descriptions: the forced pages and the pages showing graphics) and `atrium_rocrate.py` (a docstring), byte-identical to the hub's; the pin moves to the hub's squash commit before the PR opens.
* **Not in the PR:** the committed samples, regenerated from the merged code before the tags.
* The change is `atrium-translator.decisions-84.zip`, these logs `atrium-translator.agent_dev_logs.zip`.
* Logs only; not pushed.

## 2026-11-27 (evening) — atrium-project#84: ARÚP's answers, #67 adjusted

* **ARÚP (comment 7, motyc 16:25):** 1(c) and 2(b): `config` holds only what shaped the output; a file that is not a
  distribution is named by file name and SHA-512.
* **Decisions 1, 2:** `build_run_config` drops `input_path`, `output_dir`, `vocabulary` and `vocabulary_sha512`; the
  vocabulary and a local XSD are input entries (name, SHA-512, `stored: false`) on the command line and in the
  service; an XSD URL stays a setting. `/info` keeps its SHA-256 (service identity, not paradata).
* **The log files:** the command line also names each `<doc>_log.csv` it writes as an output entry (name, SHA-512,
  `stored: false`); no row enters the paradata, and the service names none (`paradata/metadata-en`).
* **Samples:** the LINDAT one regenerated (the translations byte-identical, the logs CRLF as the writer writes them,
  15/15 valid against AMČR's XSD); the EuroLLM one is for the cluster.
* **Verified:** 1190 passed, 4 skipped (Python 3.11).
* Not pushed.

## 2026-11-28 — atrium-project#84: merged, v2.0.0-beta released

* **Merged:** #66 (release prep, `b31ad49`, 11-25) and #67 (`2a46b04`, 11-28: ARÚP's answers, decisions 1, 2), squash.
  Before the merge #67 was re-pinned to the hub's `ff0a8ea` (`v1`, atrium-project#95's merge; 10 references) and got
  its samples.
* **Released:** `v2.0.0-beta` on `a2559aa` (#67 plus `CITATION.cff` `date-released: 2026-11-28`), published 11:49 UTC,
  immutable, "Record Schema 2.0 update of `atrium_document`", the curated notes above the generated part. Release run
  46141127255 green: tests, smoke, build and push with Trivy, the CVE gate and the promotion to the scanned digest,
  the OpenAPI checks, the assets (`images.json`, `openapi.json`, `atrium-translator-release.zip`). `master` = `test` =
  the tag; `CITATION.cff`, `service/openapi.json` and `para_config.txt` say 2.0.0-beta.
* **Samples:** both AMČR replace folders made again on the cluster: `ct2_translated_files/xml` (EuroLLM-1.7B) and
  `in-place_translated_files/xml` (LINDAT); runner `7f01d78`, #67's head before the sample commit, whose code is the
  tag's.
* **#61:** closed 2026-11-25 17:46 UTC by K4TEL, after #66 merged, with the check before the tags
  ([comment](https://github.com/ufal/atrium-translator/issues/61#issuecomment-7169971943)); its export was removed
  with the close (`9104bd5`), the digest and plan are kept. No open issue.
* **Not yet, in the hub:** both E2E lanes on the `2.0.0-beta` images; `doc-schema-v2`'s tag, asked of motyc on
  atrium-project#84.
* Logs only; not pushed.

## 2026-11-28 (later) — atrium-project#84 / #10: one run, two entry points (record 2.0, paradata 3.0)

* **Asked (K4TEL):** after the release, the command line and the service aligned once more on record 2.0 and
  paradata 3.0; the repositories checked for crucial problems; `agent-skill` aligned with `test`.
* **Changed:** the service's paradata name the program `translator`, as the command line's (it was
  `translator-api`). `--xsd-strict` on the command line keeps nothing of an invalid translation and fails the
  document, as the service's 422 (`process_single_file` decides for both; the service reads the validator's
  messages from `xsd_errors`); the document is listed as skipped. `detected_kind` moved from
  `config` to `parameters` on both sides. The command line rebuilds its `config` from the warm backend, so both record
  the backend's own settings. README title leads with the metadata records.
* **Tests:** `test_cli_service_parity.py` compares the two runs' paradata (program, status, `config` but the
  entry-point key `formats`, `parameters`, distributions, components, limits); the strict-XSD test asserts nothing is
  written. 1190 passed, 4 skipped; coverage 85.9 % (floor 81).
* **Left as is:** the run's counters (`vocabulary_protected_terms`, `lindat_degenerate_replies`, `xsd_validation`)
  stay in `config`, the same on both sides: `statistics` has no place for them without a change to the hub's shared
  `atrium_paradata.py` (a question for the next meeting). The batch image's `CMD` (ALTO mode) stays: Compose's
  `translator` service runs it; the docs name it research use.
* **Pushed (11-29):** #68 (`v2-beta-post` → `test`) and #69 (`agent-skill-v2-beta` → `agent-skill`), with the hub's
  atrium-project#96 (atrium-project#84); #69 got a follow-up commit for the deletions the first one missed. The
  `gh-pages` card is deployed. CI: checks green on the first commits.

## 2026-11-30 — atrium-project#16 synthetic samples; #84 defaults, XPaths, file names

* **atrium-project#16:** the real AMČR records and the anonymised ALTO page leave `data_samples/` (with the append and
  ct2 output folders and `eval/results/issue4_bakeoff_2610/bakeoff.csv`); three invented records and the synthetic ALTO
  page replace them, and `in-place_translated_files/` is regenerated from them through LINDAT (`XSD: 3/3`). The docs,
  `config.txt` and two tests follow. `.gitattributes` keeps `agent_dev_logs/` out of the release archives.
* **atrium-project#84:** the image starts with `--help`, Compose names the metadata run; an XPath that cannot be
  compiled or evaluated is refused (exit 2; 422 `invalid_xpaths`); `atrium_paradata.py` (file names
  `<run_id>-<8 hex>_<program>.json`), `docs/reference/paradata.md`, `docs/reference/outputs.md`.
* **Tests:** the suite (`-m "not slow" --cov`, Python 3.11) 1191 passed, 4 skipped, coverage 85.74 % (floor 81); ruff
  clean; `tools/docs_check.py` OK; the regenerated records valid against AMČR 2.2.
* **Not pushed;** no release. Per-PR archives with their descriptions delivered.

## 2026-12-01 — #70 (`v2-beta-fix`): the last real samples out, the logs' bytes back, CodeQL

* **atrium-project#16:** `data_samples/appended_translated_files/` and the old in-place paradata
  (`261128-111218_translator.json`, a run over the real records) removed. `ct2_translated_files/` is regenerated on the
  cluster from the invented records (its command is back in `data_samples/README.md`).
* **The sample logs:** their CRLF bytes restored, so every in-place output matches its paradata SHA-512 again;
  `.gitattributes` keeps git from converting `data_samples/*_translated_files/**` (`-text`).
* **CodeQL:** `.github/codeql/codeql-config.yml` excludes `py/xpath-injection` with the reason (the caller's XPath list
  is the API, D34); `codeql.yml` passes it after the re-pin to the new hub `v1`.
* **Docs:** the README quick start needs 2.0.1-beta or later (the invented samples); `data_samples/README.md` says
  LINDAT's service runs under its Terms of Use, the CUBBITT model is CC BY-NC-SA 4.0.
* **Not pushed.**

## 2026-12-01 (A2) — #70: CodeQL green, v2.0.1-beta

* Built on `72e8acc`, the re-pin commit that points the hub's reusables at `v1` = `8d0742d`
  (atrium-project#98). Its CodeQL check failed on the one alert the config excludes (`py/xpath-injection`,
  `utils.py:650`): `.github/workflows/codeql.yml` now passes
  `config-file: ./.github/codeql/codeql-config.yml`, which `v1`'s reusable accepts.
* `CITATION.cff` 2.0.1-beta, `date-released` 2026-12-02 (the planned tag day); `para_config.txt` `v2.0.1-beta`;
  `service/openapi.json` re-exported (`info.version` only).
* `CONTRIBUTING.md`: the Unreleased row is now v2.0.1-beta, with the invented samples, the contract fixes and
  this PR's smaller changes added.
* The in-place samples made again with 2.0.1-beta through LINDAT (`xml`: `XSD: 3/3`; `alto`): the translated
  files and logs are byte-identical, and the new paradata (`261201-091349-cb80d9d3`, `261201-091416-e3ab4cca`)
  replace the two `261130-*` files. Every SHA-512 in them matches its file. The ALTO run's paradata name the
  log but not the translated page, as before (ALTO translation is research use).
* ct2: still to be made on the cluster (`git rm -r data_samples/ct2_translated_files`, then the README's
  command).
* **Checks:** the suite (`-m "not slow" --cov`) 1191 passed, 4 skipped, coverage 85.74 % (floor 81); `check_version.py
  --tag v2.0.1-beta --require-tag` OK; the hub's `workflow_lint.py` OK.
* **Not pushed.**

## 2026-12-02 — v2.0.1-beta, round 5: failed downloads and vocabularies fail; ct2 logs' bytes back

* **The 2.1.0 work folded into v2.0.1-beta** (decided 12-01): the D13 sweep's translator findings (9, 25, 30).
  Implemented by a delegated agent, reviewed here.
* **9:** a failed download is logged as skipped and counted in `failed_files`, so the run exits 3 (also when every
  download failed). **25:** `processors/vocab.py` raises `VocabularyError` on any read error; the command line refuses
  the run (exit 1, paradata `failed`), the service stops at startup naming `VOCABULARY_PATH`. **30:** `fail()` before
  `finalize()` on failed files and on the exit-2 "no input" path.
* **34 (ALTO alignment), not taken:** the agent's `alto_approx_alignment` note labelled the approximately placed lines
  `split`, which they are not, and the paradata have no other non-failing effect; ALTO translation is research use.
  Removed here; the status stays in the CSV log, and the missing effect goes to #84.
* **Here (earlier):** the three ct2 `_log.csv` files carry the CRLF line ends their run wrote (`997af4f` had converted
  them; 7 of 10 entries named no file), and `tests/test_sample_paradata.py` checks every sample against its paradata.
  **CI:** `max-skips: 4`.
* **Checks:** the suite 1205 passed, 4 skipped, coverage 85.93 % (floor 81); ruff clean; every sample entry matches
  (10/10, 3/3, 11/11).
* **Not pushed.**

* `date-released` is 2026-12-03, the planned tag day (was 2026-12-02).
* An XPath that cannot be evaluated exits 1 (`EXIT_USAGE`, through `_refused`), not 2: `docs/usage.md`,
  `docs/reference/cli.md` and the v2.0.1-beta CONTRIBUTING row said 2 (found while checking the Galaxy wrapper).

## 2026-12-03 — atrium-project#84, #16: exact ALTO placement, OAI-PMH errors, invented ids (`v2-beta-d13`)

* **The open items of round 5,** decided with the user on 12-02: approximate placement fails unless `--fast-align`
  chose it; no new paradata effect.
* **`utils._finalize_alto_block`:** with line anchors (no `--fast-align`), lines whose words could only be spread by
  word count note `TRANSLATION_RERUN_ROUNDS` `skipped` (`_note_lines_approximated`), so the file fails: exit 3, 422
  `limit_exceeded`. With `--fast-align` they stay `approx_alignment` in the CSV log.
* **`main.fetch_xml_from_url`:** an OAI-PMH `<error>` answer (HTTP 200) raises, so it is a failed download (exit 3).
  Found while replacing the URL list: AMČR answers `idDoesNotExist` for the invented ids.
* **`amcr-inputs.txt` → `amcr-inputs.example.txt`** (the three invented records' GetRecord URLs). Real ids
  and quoted field text in `test_api.py`, `test_api_contract.py`,
  `test_xsd_validation.py` and `test_ct2_translator.py` replaced with invented ones.
* **Tests:** the approximate-placement failure (both block shapes), `--fast-align` notes nothing, the OAI-PMH error and
  a normal OAI-PMH record. The new tests fail on v2.0.1-beta.
* **Docs:** README limits, `usage.md`, `how-it-works.md`, `reference/outputs.md`, `development.md`,
  `data_samples/README.md`; the CONTRIBUTING row for the next release.
* **Not pushed.**

## 2026-12-04 — atrium-project#84: detection without its model fails; the ALTO-placement failure documented

* **Asked (the user, 12-03):** close what the audit of the open issues found (atrium-project#67 as the umbrella).
* **Changed:**
  * `processors/identifier.py`: `candidates()` raises `LanguageIdentificationError` when the model is not loaded or
    a prediction fails (it returned `[]`, and the segment was translated from the fallback language as if
    detected); text without letters still gives `[]`.
  * `main.py` and `service/api.py`: `source_lang=auto` with a model that did not load is refused before anything
    is translated (exit 1; 501, `cause: dependency_missing`); an explicit source language needs no model.
    `service/openapi.json` re-exported (501 on `/translate`).
  * Docs: the 3 December ALTO-placement failure in `service/README.md` (the `fast_align` row, the 422 row, the
    limits table), `docs/reference/cli.md` and the troubleshooting table; the language-model refusal there too.
  * The vendored `atrium_limits.py`; the CONTRIBUTING `v2.0.2-beta` row.
* **Tests:** `test_identifier.py`, `test_degraded_startup.py`, `test_cli_exit_codes.py`: 1213 passed, 4 skipped.
* **Not pushed.**

## 2026-12-04 — v2.0.2-beta prepared

* **Asked (the user, 12-04):** release notes for the tools ready to tag, and the version bump.
* **Merged before it:** #72 and #74 (the `v2-beta-d13` round and the audit round).
* **Changed:** `CITATION.cff` (`2.0.2-beta`, 2026-12-04), `para_config.txt`, `service/openapi.json`
  re-exported (the version only). The CONTRIBUTING `v2.0.2-beta` row: the audit round's text had gone into the
  Status column; it now follows the d13 text in Highlights, and Status is empty, as for a released row.
* **Docs:** README, `data_samples/README.md` and `docs/reference/outputs.md` say the sample outputs were made with
  v2.0.1-beta (they said "this version"). A 2.0.2-beta run of them is not repeated here (LINDAT).
* **Checks:** `check_version.py --tag v2.0.2-beta --require-tag` passes; the fast suite passes.
* **Not pushed.**

## 2026-12-06 — the research split: the ALTO option, `ct2` and the bake-off leave `test`

* **Asked (the user, 12-04):** the default branches carry the production tool only; experimental code and docs
  live on a `research` branch in every tool repository (motyc on atrium-keyword-extract#2, `7411504181`; the user,
  `7411736657`). Here: the ALTO input option as a whole, the self-hosted `ct2` backend and the research tools.
* **Moved to `research`:**
  * ALTO: `--alto`, `--fast-align`, the batching and the dual-pass reconstruction (`utils.py`, 1,911 → 816 lines),
    the `is_alto` and `fast_align` fields of `/translate`, `tests/test_alignment.py`, `tests/fixtures/sample.alto.xml`,
    the ALTO cases of about 20 test files, the synthetic ALTO page and its outputs;
  * `ct2`: `processors/ct2_translator.py`, `requirements-ct2.txt`, its limits, registry entry, licence rows and tests,
    `data_samples/ct2_translated_files/`;
  * research tools: `eval/bakeoff.py`, `eval/requirements-eval.txt`, `eval/results/`, `eval/langid_report.py`,
    `docs/evaluation/backends.md`.
* **Stays:** metadata translation through LINDAT, `openai_compatible`, `--output-mode append`, Tag-and-Protect with
  `load_vocab.py`, `eval/lindat_probe.py`, `amcr-fields.example.txt`, `amcr-inputs.example.txt`.
* **Refused now:** an ALTO file, told by its root element (`utils.xml_kind`). A folder scan leaves `*.alto.xml` out;
  any other ALTO file fails its document (exit 3); `/translate` answers 422 `alto_not_translated`. The command line
  requires `--xpaths`. `TranslateResponse.type` stays, always `metadata`; `/info` lists `AMCR Metadata XML` only; the
  run config loses `mode` and `fast_align`, and the paradata lose `detected_kind`.
* **Shared:** the hub pin `0ba471d`; `atrium_document.schema.json`, `atrium_rocrate.py` and
  `tests/test_atrium_rocrate.py` re-vendored (atrium-project#104); `service/openapi.json` re-exported (the record
  schema's further terms; the removed request fields).
* **Docs:** README, the service README, usage, how-it-works, configuration, development, the references (CLI, outputs,
  paradata, licences, vocabulary), the decisions (backend choice, output mode, history), `translation-backends.md`,
  `data_samples/README.md`, CONTRIBUTING (the `research` row and section; the `v2.1.0-beta` row). Links to moved pages
  point to the `research` branch.
* **CI:** `max-skips` 4 → 3: the three ALTO tests that skipped are gone.
* **Checks:** the test lane: 1001 passed, 3 skipped, coverage 85 %. The meta-contract lane (`requirements-test.txt`
  alone): 36 passed. The stub integration lane: 7 passed. ruff check and format; the hub's `docs_check.py`,
  `runbook_check.py` and `ci/image_closure.py`.
* **Branch:** `research` is cut from `test` before this pull request merges. Afterwards it takes fixes from `test`
  file by file, never by merge or rebase: either replays the split and deletes the moved files (found 12-06 on
  nlp-enrich).
* **Follow-up:** the `agent-skill` branch's client sends no field list, so the service on `test` refuses what it sends
  (`missing_xpaths`, or `alto_not_translated` for an ALTO page).
* **Not pushed.**

## 2026-12-06 — before 2.1.0-beta: the moved parts named with their links

* **Asked (the user, 12-06):** review `test`, `master` and `research` and close the gaps before 2.1.0-beta; `research`
  never tracks `test` and takes the files `test` updated by name at each tag release.
* **Found:** #76 merged as `9e2de84`; `research` (`4571345`) synced from it by file, no file lost, no old pin. The
  README named only the bake-off on `research`; `data_samples/README.md` did not name the moved samples; the
  `v2.1.0-beta` row left out `processors/ct2_translator.py`, `eval/requirements-eval.txt`, the samples and the
  tests; the v0.5.0 note still pointed to `tests/test_alignment.py` as if on `test`.
* **Docs:** the README's "On the `research` branch" section names every moved part with a link and says none is a
  pipeline step; `data_samples/README.md` names the moved samples; the `v2.1.0-beta` row is complete and links the
  branch; CONTRIBUTING's research section says how it is synced.
* **Logs:** a Status line in `doc-schema-v2.plan.md`.
* **Still open, reported:** the `agent-skill` branch's client offers ALTO and sends no field list by default; this
  round's agent-skill pull request makes it metadata-only.
* **The sync at each tag:** the pull request carries this repository's script, rehearsed with this branch standing in
  for `v2.1.0-beta`.
* **Not pushed.**

## 2026-12-09 — atrium-project#84 Q23: the job crate through `/translate`; the files as parameters
* **Asked (the user, 12-08/09):** every service operation that returns paradata takes and returns the hub's job
  crate (one block per service, merged into `paradata/<distribution>`).
* **Done (not pushed):**
  * The shared modules are re-vendored from the hub's #84 Q23 commit.
  * `/translate` takes `paradata_job` (form part, checked before any translation) and returns it with the call's
    run in the translator's block: `paradata_job` with `response_format=json`, or the part `paradata-job.json` of
    `multipart/mixed`.
    * A bare XML answer cannot carry it, so that request is refused (422 `invalid_paradata_job`).
    * A part that is not a job crate also gets 422; a re-run under `ATRIUM_PARADATA_JOB_ON_RERUN=fail` gets 409,
      which `/translate` declares (the hub's follow-up rule).
    * `service/openapi.json` is re-exported.
  * **The vocabulary, a local XSD and the field list are parameters**, not `object`: `vocabulary`, `xsd` and
    `xpaths_file`, each `{name, sha512}` (`main.run_file_parameters`, which replaces `run_input_files`). They shaped
    the translation but are no distribution, so `paradata/metadata-en` reads `metadata` alone and keeps them visible.
  * `.env.example` documents `ATRIUM_PARADATA_JOB` and `ATRIUM_PARADATA_JOB_ON_RERUN`.
  * Docs: `service/README.md` (the field, the part, the errors, the setting), `docs/reference/paradata.md`,
    `data_samples/README.md` and the CONTRIBUTING `v2.1.0-beta` row. The data samples keep their paradata as
    written.
* **Tests:** three job-crate tests in `tests/test_api.py` (JSON, multipart, refusals). The parity test checks the
  files as parameters on both sides. The fast lane gives 1038 passed, 3 skipped, run in a Python 3.11 venv
  (fasttext-wheel needs numpy below 2).
* **Not pushed;** the pins move after the hub merges.

## 2026-12-13 — atrium-project#77: the `ct2` backend back on `test`

* **Asked:** motyc, reviewing the 2.1.0-beta exclusions on atrium-project#77, whether the pilot can still translate
  metadata without `ct2`; K4TEL: the local option comes back to the default branch.
* **Restored from `research`:** `processors/ct2_translator.py`, `requirements-ct2.txt`, `test_ct2_translator.py`,
  `test_ct2_backend.py`; the ct2 hunks of `9e2de84` only (no ALTO): the registry entry, `utils._retrying` and the
  re-run round, `warm()` in `main.py` and the service's lifespan, the `CT2_*` limits, settings, guards and licence
  components, the closure entry, and the ct2 tests in seven suites.
* **New:** the `ct2` Dockerfile target (`FROM api`, `CT2_CUDA` build argument) and compose `translator-ct2` (profile
  `ct2`, `pull_policy: build`, the model mounted read-only); `/models/` ignored.
* **Found on a real run** (opus-mt-cs-en converted to int8, the three sample records, CPU): replies kept their
  SentencePiece pieces (`▁Finder's▁report`), decoded with the source-side model. Fixed: the target-side model
  (`target.spm` beside `CT2_SP_MODEL`, or `CT2_TARGET_SP_MODEL`); the same run then gives clean English, and its
  paradata name the model by directory, with no path.
* **Docs:** README, `translation-backends.md` (a new section: install, convert, families, what to expect),
  `configuration.md`, `how-it-works.md` (three backends), `reference/cli.md`, `reference/licences.md`,
  `development.md`, `decisions/backend-choice.md` and `history.md`, `service/README.md`, `data_samples/README.md`.
* **Tests:** 1136 passed, 3 skipped with ctranslate2 installed; without it the real-library test skips, so
  `docker.yml`'s `max-skips` is 4 (3 after the split, plus that one).
* **Not pushed.**

## 2026-12-14 — atrium-project#84: ARÚP's answers of 13 December

* **Answered (motyc, 12-13, [atrium-project#84](https://github.com/ufal/atrium-project/issues/84#issuecomment-7677181580)):**
  7 (a), the pipeline asks `/translate` for JSON or multipart, which carry the paradata; the bare XML default stays.
* **Done (not pushed):** `service/README.md` says so; the shared modules re-vendored (the record schema's page and
  term rules, the reason `invalid_original_name` in the published registry), `service/openapi.json` re-exported;
  the CONTRIBUTING row. No code change.
* **Checked:** the fast lane gives 1143 passed, 4 skipped on Python 3.11 (fasttext-wheel has no 3.13 wheel); ruff
  is clean.
* **Not pushed;** the pins move after the hub merges.

## 2026-12-14 — v2.1.0-beta prepared (atrium-project#77)

* **Asked (the user, 12-14):** the release check before the pilot handover, and the version bump for the tag.
* **Merged before it:** the research split, the job crate, ARÚP's answers of 13 December (atrium-project#84), all on
  `test` with green checks; the hub's `v1` (`a27c78f`) pinned, the shared modules identical to the hub's.
* **Changed:** `CITATION.cff` (`2.1.0-beta`; `date-released` is the tag day), `para_config.txt`, `service/openapi.json`
  re-exported (the version only). The CONTRIBUTING `v2.1.0-beta` row: Status empty, as for a released row.
* **Fixed (the user's cluster check of `ct2`, 12-14):** `CT2_MODEL_DIR` set to a folder holding the converted model
  in a subfolder (`models/ct2/eurollm-1.7b-int8`) ended the CLI with CTranslate2's bare `RuntimeError` (`Unable to
  open file 'model.bin'`). `_load_engine` now raises a `TranslationError` naming the fix and the subfolder that
  holds a model (`_model_dir_hint`); two tests in `tests/test_ct2_backend.py`; `docs/translation-backends.md` and
  the CONTRIBUTING row say so. Opus-MT cs→en converted into its own folder then gives 3/3 records valid against
  AMČR 2.2 (`--xsd-strict`), and the service's `json` answer carries the paradata.
* **Checks:** `check_version.py --tag v2.1.0-beta --require-tag` passes; the fast suite gives 1138 passed, 3 skipped
  (with `requirements-ct2.txt`); `-m integration` 7 passed; ruff is clean.
* **Samples (the user, 12-14):** both runs made again on the cluster with this release's code: LINDAT in
  `in-place_translated_files/xml/`, and the `ct2` backend with Opus-MT cs→en (int8, CPU) in
  `ct2_translated_files/xml/`; 3/3 records valid against AMČR 2.2 with `--xsd-strict`, every field `ok`.
  `data_samples/README.md`, the README's research list and the CONTRIBUTING row now say that `ct2_translated_files/`
  on `test` is this run; the older EuroLLM run stays on `research`. The fast suite gives 1140 passed, 3 skipped.
* **Not pushed;** the tag waits for motyc's agreement on atrium-project#77.

## 2026-12-14 — the shared modules re-vendored for docproc 1.1 (ARUP-CAS/aiscr-docs-pipeline#21, #22)

* The hub's docproc 1.1 change, copied as it is: `atrium_page_selection.py` reads 1.1's routing (`forced`,
  `atr_pages`, `select_pages(..., assembled=)`); `atrium_paradata.py`/`atrium_rocrate.py` name the ATR's docproc of
  the forced pages `docproc-atr` (not stored); the record schema's and the service's wording of the routing.
  `service/openapi.json` re-exported (descriptions only). No logic of this tool changes.
* **Not pushed;** the hub pins move with the copies once the hub commit exists.

## 2026-12-15 — tool ids of unreleased builds (ARUP-CAS/aiscr-docs-pipeline#13)

* **Re-vendored from the hub:** `atrium_rocrate.py` and `tests/test_atrium_rocrate.py`. A run's tool is its release
  page only for a released version; a build whose version names its commit (`git-<sha>`, `0.1.0.dev0+<sha>`) is
  `<repository>/tree/<sha>`, any other development version its repository. The cluster run of 15 December had named
  the ATR's dev build and the hub's assemble step by release pages that do not exist. No logic of this tool changes.
* **Not pushed;** the hub pins move with the copies once the hub commit exists.

## 2026-12-15 (second round) — before v2.1.0-beta: the ATR's run in the job crate

* **Re-vendored from the hub:** `atrium_paradata.py`, `atrium_rocrate.py` and `tests/test_atrium_rocrate.py`.
  `atrium_rocrate.py --job-add-atr CRATE --atr-output FILE [--atr-stored] [--original-sha512 HEX]` adds the open
  ATR's run to a document's job crate from the ATR's own RO-Crate (`atrium_paradata.atr_run_record`): the ATR and
  its components with their own licences, a dated run, the original by name and SHA-512, and the exact bytes it
  wrote as `atr/docproc-json` (stored) or `docproc-atr` (not stored). The stored docproc's paradata no longer name
  an "unidentified" ATR run (aiscr-docs-pipeline#13).
* **Release row:** `CONTRIBUTING.md`'s `v2.1.0-beta` row names the docproc 1.1 and ATR work.
* **Not pushed;** the hub pins move with the copies once the hub commit exists.

## 2026-12-16 — #89 merged: the spec re-exported for the re-vendored record schema

* **Merged** into `test` and `master` at 19:48 (`883a801`): `service/openapi.json` re-exported for #121's record schema;
  every check green.

## 2026-12-17 — the round `test-schema-adapt`: the re-vendor; the pilot's backend later

* **Re-vendored:** `atrium_assemble.py` and `tests/test_atrium_assemble.py`, the pipeline's assemble step that AMČR's
  worker imports (ARUP-CAS/aiscr-docs-pipeline#13), registered in `ruff.toml`. Not used by this tool; the test's
  schema check is not defined here (no docproc schema), so no skip is added. The pins move with
  `scripts/pin_hub_reusables.py` once the hub's pull request merges and `v1` moves.
* **Docs:** the README says the pilot's backend is chosen when metadata translation joins it (atrium-project#77,
  12-17); the development tree lists the vendored files.
* **Not pushed.**

## 2026-12-18 — v2.1.1-beta prepared (to tag on 21 December)

* **Why:** the merges since v2.1.0-beta (see the release row) go out as a patch release, so that the chain's proof
  run for atrium-project#84's `doc-schema-v2` runs at a tag; a run from `test` names v2.1.0-beta in its crates.
* **Version:** `CITATION.cff` 2.1.1-beta, released 2026-12-21; `para_config.txt` v2.1.1-beta
  (`check_version.py --tag v2.1.1-beta --require-tag` agrees); `service/openapi.json` re-exported with
  `atrium_openapi.py export` (only `info.version` changes).
* **Workflows:** the hub's reusables pinned to `a3b45c2` (`v1` to move there; `scripts/pin_hub_reusables.py`); the
  shared files are in parity with the hub at that commit (`revendor_shared.sh --check`, 29 files).
* **CONTRIBUTING:** the v2.1.1-beta row.
* **Checked:** the test suite; the hub's `workflow_lint.py --require-sha-pins --event-driven`. **Not pushed.**
