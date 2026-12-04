"""
tests/test_cli_exit_codes.py — the batch CLI must tell its caller what happened.

`main()` had no `sys.exit` anywhere and every failure path was a bare `return`,
so `python main.py` exited **0** for a missing input path, a missing mode flag,
an unloadable XSD, an empty input directory, and for a batch in which every
single document failed. A Kubernetes `Job` or a cron wrapper around the batch
image therefore reported success for a run that translated nothing at all — the
one signal an operator has, inverted.

Per-file failures are still caught inside `process_single_file()` so that one bad
document does not abandon the batch; that behaviour is correct and is kept. What
changed is that the batch now reports them.

These tests run `main()` in an isolated cwd: `config.txt` in the repo root
supplies `fields`/`formats`, so a test that runs from the repo root silently gets
a valid configuration and cannot see the usage paths at all.
"""

import pytest

import main as main_module
from main import EXIT_FAILED, EXIT_NO_INPUT, EXIT_OK, EXIT_USAGE

_ALTO = """<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="http://www.loc.gov/standards/alto/ns-v2#">
  <Layout><Page ID="P1" PHYSICAL_IMG_NR="1" WIDTH="100" HEIGHT="100">
    <PrintSpace><TextBlock ID="B1"><TextLine ID="L1">
      <String ID="S1" CONTENT="Ahoj" HPOS="0" VPOS="0" WIDTH="10" HEIGHT="5"/>
    </TextLine></TextBlock></PrintSpace>
  </Page></Layout>
</alto>
"""


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """Run from a directory with no config.txt, so argv alone decides."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _run(monkeypatch, *argv) -> int:
    monkeypatch.setattr("sys.argv", ["main.py", *argv])
    return main_module.main()


def test_missing_input_path_is_a_usage_error(isolated, monkeypatch):
    assert _run(monkeypatch, str(isolated / "nope"), "--alto", "-o", str(isolated / "out")) == EXIT_USAGE


_AMCR = """<?xml version="1.0" encoding="UTF-8"?>
<amcr:amcr xmlns:amcr="https://api.aiscr.cz/schema/amcr/2.2/"><amcr:nazev>Davle</amcr:nazev></amcr:amcr>
"""


def test_an_explicit_metadata_run_without_targets_is_a_usage_error(isolated, monkeypatch):
    doc = isolated / "record.xml"
    doc.write_text(_AMCR)
    # --formats names the mode (metadata), and there is no --xpaths and no config.txt `fields`.
    assert _run(monkeypatch, str(doc), "--formats", "xml", "-o", str(isolated / "out")) == EXIT_USAGE


def test_without_a_mode_flag_a_record_without_targets_is_a_failed_document(isolated, monkeypatch):
    """No --alto, --xpaths or --formats: since v1.6.0-beta the file's root element decides, as
    /translate decides an upload sent without is_alto (atrium-project#72). This used to be a usage
    error. A metadata record still needs XPath targets: without them it fails, before any call."""
    doc = isolated / "record.xml"
    doc.write_text(_AMCR)
    assert _run(monkeypatch, str(doc), "-o", str(isolated / "out")) == EXIT_FAILED


def _never_translate(monkeypatch):
    """Fail the test if any document reaches translation."""

    def refuse(**kwargs):
        raise AssertionError(f"{kwargs['file_path']} was translated")

    monkeypatch.setattr(main_module, "process_single_file", refuse)


@pytest.mark.parametrize(
    "field_list",
    [
        None,  # --xpaths names a file that does not exist
        "",  # an empty file
        "\n   \n",  # blank lines only
        "# a comment\n   # an indented comment\n\n",  # comments only
    ],
    ids=["missing", "empty", "blank", "comments-only"],
)
def test_a_metadata_run_without_a_usable_field_list_is_refused_before_translating(isolated, monkeypatch, field_list):
    """The service answers 422 `missing_xpaths`; the command line used to copy each record
    untranslated and exit 0. It now stops with a usage error before any document is translated."""
    doc = isolated / "record.xml"
    doc.write_text(_AMCR)
    fields = isolated / "fields.txt"
    if field_list is not None:
        fields.write_text(field_list, encoding="utf-8")
    _never_translate(monkeypatch)

    code = _run(monkeypatch, str(doc), "--xpaths", str(fields), "-o", str(isolated / "out"))
    assert code == EXIT_USAGE
    assert not list((isolated / "out").glob("*.xml"))


@pytest.mark.parametrize(
    "bad_xpath",
    ["//amcr:amcr/amcr:dokument/amcr:popis[", "//tei:TEI/tei:text"],
    ids=["syntax-error", "unknown-prefix"],
)
def test_a_field_list_with_an_xpath_that_cannot_be_evaluated_is_refused(isolated, monkeypatch, bad_xpath):
    """An XPath with a syntax error or a prefix other than amcr:/oai: used to be logged and skipped,
    leaving that field in Czech in a run that exited 0 (D13). Now the run stops before translating."""
    doc = isolated / "record.xml"
    doc.write_text(_AMCR)
    fields = isolated / "fields.txt"
    fields.write_text(f"//amcr:amcr/amcr:dokument/amcr:poznamka\n{bad_xpath}\n", encoding="utf-8")
    _never_translate(monkeypatch)

    code = _run(monkeypatch, str(doc), "--xpaths", str(fields), "-o", str(isolated / "out"))
    assert code == EXIT_USAGE
    assert not list((isolated / "out").glob("*.xml"))


def test_a_refused_run_says_failed_in_its_paradata(isolated, monkeypatch):
    """A usage error found once the run has started writes paradata that say `failed`
    (atrium-project#84, D13), not `completed` with nothing in them."""
    import json

    doc = isolated / "record.xml"
    doc.write_text(_AMCR)
    _never_translate(monkeypatch)

    code = _run(monkeypatch, str(doc), "--xpaths", str(isolated / "none.txt"), "-o", str(isolated / "out"))
    assert code == EXIT_USAGE
    (paradata,) = (isolated / "out" / "paradata").glob("*_translator.json")
    record = json.loads(paradata.read_text(encoding="utf-8"))
    assert record["action_status"] == "failed"
    assert record["error"].startswith("usage error")


def test_an_indented_comment_is_not_an_xpath(isolated):
    """A comment is a line that starts with `#` after its leading spaces, as in the service."""
    fields = isolated / "fields.txt"
    fields.write_text("# AMČR fields\n  # an indented comment\n\n  //amcr:nazev  \n", encoding="utf-8")
    assert main_module._read_xpaths(fields) == ["//amcr:nazev"]


def test_a_metadata_run_gets_the_field_list(isolated, monkeypatch):
    doc = isolated / "record.xml"
    doc.write_text(_AMCR)
    fields = isolated / "fields.txt"
    fields.write_text("  # the title\n//amcr:nazev\n", encoding="utf-8")
    seen = []

    def translate(**kwargs):
        seen.append(kwargs["xpaths_list"])
        return True, 0

    monkeypatch.setattr(main_module, "process_single_file", translate)
    code = _run(monkeypatch, str(doc), "--xpaths", str(fields), "-o", str(isolated / "out"))
    assert code == EXIT_OK
    assert seen == [["//amcr:nazev"]]


def test_empty_input_directory_reports_no_input(isolated, monkeypatch):
    empty = isolated / "empty"
    empty.mkdir()
    assert (
        _run(monkeypatch, str(empty), "--alto", "--formats", "alto.xml", "-o", str(isolated / "out")) == EXIT_NO_INPUT
    )


def test_detection_without_the_model_is_refused_before_translating(isolated, monkeypatch):
    """`--source_lang auto` needs the language-identification model. Without it every segment was
    translated from the fallback language as if detected; the run now stops first (D13, atrium-project#84)
    with a usage error and paradata that say `failed`."""
    import json

    class _Unloaded:
        model = None
        load_error = "OSError: offline"

    doc = isolated / "sample.alto.xml"
    doc.write_text(_ALTO)
    monkeypatch.setattr(main_module, "LanguageIdentifier", _Unloaded)
    _never_translate(monkeypatch)

    code = _run(
        monkeypatch, str(doc), "--alto", "--formats", "alto.xml", "--source_lang", "auto", "-o", str(isolated / "out")
    )
    assert code == EXIT_USAGE
    (paradata,) = (isolated / "out" / "paradata").glob("*_translator.json")
    assert json.loads(paradata.read_text(encoding="utf-8"))["action_status"] == "failed"


def test_a_failed_document_is_reported(isolated, monkeypatch):
    """A batch where every document fails must not exit 0."""
    doc = isolated / "sample.alto.xml"
    doc.write_text(_ALTO)
    monkeypatch.setattr(main_module, "process_single_file", lambda **kwargs: (False, 0))

    code = _run(monkeypatch, str(doc), "--alto", "--formats", "alto.xml", "-o", str(isolated / "out"))
    assert code == EXIT_FAILED


def test_a_successful_document_exits_ok(isolated, monkeypatch):
    doc = isolated / "sample.alto.xml"
    doc.write_text(_ALTO)
    monkeypatch.setattr(main_module, "process_single_file", lambda **kwargs: (True, 0))

    code = _run(monkeypatch, str(doc), "--alto", "--formats", "alto.xml", "-o", str(isolated / "out"))
    assert code == EXIT_OK


def test_exit_codes_are_distinct():
    """Each outcome a caller would branch on needs its own code."""
    assert len({EXIT_OK, EXIT_USAGE, EXIT_NO_INPUT, EXIT_FAILED}) == 4
    assert EXIT_OK == 0


# ── what the run's paradata say, and URLs that cannot be downloaded (D13) ──────────────────────


def _paradata(out):
    import json

    (path,) = (out / "paradata").glob("*_translator.json")
    return json.loads(path.read_text(encoding="utf-8"))


def test_a_failed_document_says_failed_in_the_paradata(isolated, monkeypatch):
    """The run exited 3 while its paradata said `completed`."""
    doc = isolated / "sample.alto.xml"
    doc.write_text(_ALTO)
    monkeypatch.setattr(main_module, "process_single_file", lambda **kwargs: (False, 0))

    out = isolated / "out"
    assert _run(monkeypatch, str(doc), "--alto", "--formats", "alto.xml", "-o", str(out)) == EXIT_FAILED
    record = _paradata(out)
    assert record["action_status"] == "failed"
    assert record["error"] == "1 of 1 document(s) failed"


def test_no_input_says_failed_in_the_paradata(isolated, monkeypatch):
    empty = isolated / "empty"
    empty.mkdir()
    out = isolated / "out"
    assert _run(monkeypatch, str(empty), "--alto", "--formats", "alto.xml", "-o", str(out)) == EXIT_NO_INPUT
    assert _paradata(out)["action_status"] == "failed"


def _url_list(isolated, monkeypatch, downloaded):
    """A URL list of two records; *downloaded* says which of them download."""
    urls = isolated / "urls.txt"
    urls.write_text("https://api.aiscr.cz/id/C-TX-1\nhttps://api.aiscr.cz/id/C-TX-2\n", encoding="utf-8")
    fields = isolated / "fields.txt"
    fields.write_text("//amcr:nazev\n", encoding="utf-8")

    def fetch(url, download_dir):
        if url not in downloaded:
            print(f"[ERROR] Failed to download {url}: offline")
            return None
        local = download_dir / f"{url.rsplit('/', 1)[-1]}.xml"
        local.write_text(_AMCR, encoding="utf-8")
        return local

    monkeypatch.setattr(main_module, "fetch_xml_from_url", fetch)
    seen = []
    monkeypatch.setattr(
        main_module, "process_single_file", lambda **kw: (seen.append(kw["file_path"].name), (True, 0))[1]
    )
    return urls, fields, seen


def test_a_url_that_cannot_be_downloaded_fails_the_run(isolated, monkeypatch):
    """It used to print `[ERROR] Failed to download` and be left out: the run exited 0."""
    urls, fields, seen = _url_list(isolated, monkeypatch, downloaded={"https://api.aiscr.cz/id/C-TX-1"})
    out = isolated / "out"
    code = _run(monkeypatch, str(urls), "--xpaths", str(fields), "--formats", "xml,txt", "-o", str(out))
    assert code == EXIT_FAILED
    assert seen == ["C-TX-1.xml"], "the record that downloaded is still translated"
    record = _paradata(out)
    assert record["action_status"] == "failed"
    assert record["statistics"]["input_files_total"] == 2
    (skipped,) = record["skipped_files_detail"]
    assert skipped["file"] == "C-TX-2" and "https://api.aiscr.cz/id/C-TX-2" in skipped["reason"]


def test_a_url_list_whose_every_download_fails_is_a_failed_run_not_no_input(isolated, monkeypatch):
    folder = isolated / "in"
    folder.mkdir()
    urls, fields, seen = _url_list(isolated, monkeypatch, downloaded=set())
    urls.rename(folder / "urls.txt")
    out = isolated / "out"
    code = _run(monkeypatch, str(folder), "--xpaths", str(fields), "--formats", "xml,txt", "-o", str(out))
    assert code == EXIT_FAILED
    assert seen == []
    record = _paradata(out)
    assert record["action_status"] == "failed"
    assert [entry["file"] for entry in record["skipped_files_detail"]] == ["C-TX-1", "C-TX-2"]


def test_a_vocabulary_that_cannot_be_read_stops_the_run(isolated, monkeypatch):
    """D13: the command line checked only that the file exists. One with a bad byte in row 3 was
    applied with rows 1 and 2, after a warning, and the run exited 0."""
    doc = isolated / "sample.alto.xml"
    doc.write_text(_ALTO)
    vocab = isolated / "vocabulary.csv"
    vocab.write_bytes("source_lemma,target_translation\nkostel,church\n".encode() + b"hrob,gr\xe1ve\n")
    _never_translate(monkeypatch)

    out = isolated / "out"
    code = _run(monkeypatch, str(doc), "--alto", "--vocabulary", str(vocab), "-o", str(out))
    assert code == EXIT_USAGE
    assert _paradata(out)["action_status"] == "failed"
