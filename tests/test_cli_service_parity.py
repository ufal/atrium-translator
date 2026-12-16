"""
tests/test_cli_service_parity.py — the command line and `/translate` translate alike (atrium-project#72).

The same ALTO page and the same AMČR record go through `main.main()` and through `/translate`, with one
stub backend on both sides: the translated XML, the log rows and the record's `translations` block must be
equal. The other checks pin what v1.6.0-beta aligned:

* the kind of a file is decided by its root element (`utils.xml_kind`) on both sides when the caller does
  not say: no `--alto`/`--xpaths`/`--formats`, no `is_alto`; a mode the caller names is kept;
* the service's opt-in fields `fast_align`, `include_log`, `include_record`, `xsd_strict` (with `XSD_PATH`)
  and its `document_json_schema_error`;
* the command line's `-o <file>.xml`, `.txt` URL lists inside a directory, and one record per document in
  a batch.

v1.7.0-beta: the service's paradata records the run's outcome keys as the command line's does
(`main.run_outcome_config`), and a query boolean that cannot be read is refused (422) as the same form
value is, instead of meaning its default.

v2.0.0-beta (atrium-project#84 decisions 1 and 2): both sides' paradata `config` name the input, the output,
the vocabulary and a local XSD by file or folder name, never by path, and fingerprint the vocabulary by
SHA-512 (`vocabulary_sha512`); `/info` keeps its SHA-256.

What stays apart by design (directories and URL lists on the command line only; backend, vocabulary and
XPaths set per deployment in the service): docs/usage.md "The command line and the service".
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from lxml import etree

import main as main_module
from main import EXIT_FAILED, EXIT_OK, EXIT_USAGE, translated_filename
from service import api as api_module
from utils import load_xsd

client = TestClient(api_module.app)

_ALTO = """<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="http://www.loc.gov/standards/alto/ns-v2#">
  <Layout><Page ID="P1" PHYSICAL_IMG_NR="1" WIDTH="1000" HEIGHT="1000"><PrintSpace>
    <TextBlock ID="B1">
      <TextLine ID="L1"><String ID="S1" CONTENT="Výzkum"/><String ID="S2" CONTENT="hradiště"/></TextLine>
      <TextLine ID="L2"><String ID="S3" CONTENT="u"/><String ID="S4" CONTENT="Davle"/></TextLine>
    </TextBlock>
  </PrintSpace></Page></Layout>
</alto>
"""

_AMCR = """<?xml version="1.0" encoding="UTF-8"?>
<amcr:amcr xmlns:amcr="https://api.aiscr.cz/schema/amcr/2.2/"><amcr:nazev>Výzkum hradiště u Davle</amcr:nazev></amcr:amcr>
"""

_XPATHS = "//amcr:amcr/amcr:nazev\n"

#: A schema the AMČR fixture and its translation satisfy, and one they do not.
_XSD_OK = """<?xml version="1.0"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="https://api.aiscr.cz/schema/amcr/2.2/"
           xmlns:amcr="https://api.aiscr.cz/schema/amcr/2.2/" elementFormDefault="qualified">
  <xs:element name="amcr"><xs:complexType><xs:sequence>
    <xs:element name="nazev" type="xs:string"/>
  </xs:sequence></xs:complexType></xs:element>
</xs:schema>
"""
_XSD_STRICTER = _XSD_OK.replace(
    '<xs:element name="nazev" type="xs:string"/>', '<xs:element name="ident_cely" type="xs:string"/>'
)


class StubBackend:
    """A deterministic backend: each line comes back prefixed, so the alignment keeps the line count."""

    name = "stub"
    supports_glossary = False
    vocabulary: dict = {}
    protected_count = 0

    def translate(self, text, src_lang, tgt_lang="en"):
        return "\n".join(f"EN {line}" if line.strip() else line for line in str(text).split("\n"))

    def supported_languages(self):
        return ["cs", "en"]

    def reset_protected_count(self):
        self.protected_count = 0

    def license_components(self, vocab_loaded):
        return []

    def describe(self):
        return {"stub_model": "echo"}


@pytest.fixture
def stub(monkeypatch, tmp_path):
    """The same stub backend for main() and /translate, and an isolated working directory."""
    backend = StubBackend()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main_module, "get_backend", lambda *a, **k: backend)
    monkeypatch.setattr(
        api_module,
        "models",
        {"translator": backend, "identifier": None, "xsd_schema": None},
    )
    (tmp_path / "fields.txt").write_text(_XPATHS, encoding="utf-8")
    return backend


#: An AMČR seed's source: what a sent record names the original by.
_SOURCE = {"sha512": "a" * 128, "filename": "scan.pdf", "media_type": "application/pdf"}


def _cli(monkeypatch, *argv) -> int:
    monkeypatch.setattr("sys.argv", ["main.py", *argv])
    return main_module.main()


def _canonical(xml_bytes: bytes) -> bytes:
    return etree.tostring(etree.fromstring(xml_bytes), method="c14n")


def _rows(csv_text: str) -> list:
    return list(csv.reader(io.StringIO(csv_text)))


def _translations(paradata: dict) -> dict:
    """The run's translation facts per document (its `translations` parameter, paradata 3.0)."""
    return json.loads(json.dumps((paradata.get("parameters") or {}).get("translations") or {}))


def _service(name: str, body: str, **data) -> dict:
    # The field list comes with the request (D34); it is ignored for ALTO.
    form = {"source_lang": "cs", "response_format": "json", "include_log": "true", "xpaths": _XPATHS}
    form.update({key: str(value).lower() for key, value in data.items()})
    response = client.post("/translate", files={"file": (name, body.encode("utf-8"), "application/xml")}, data=form)
    assert response.status_code == 200, response.text[:600]
    return response.json()


@pytest.mark.parametrize(
    ("name", "body", "cli_flags"),
    [
        ("CTX000000003-1.alto.xml", _ALTO, []),  # no mode flag: the root element decides
        ("C-TX-201750164.xml", _AMCR, ["--xpaths", "fields.txt"]),
    ],
)
def test_the_same_input_gives_the_same_xml_log_and_record(stub, monkeypatch, tmp_path, name, body, cli_flags):
    source = tmp_path / "in" / name
    source.parent.mkdir()
    source.write_text(body, encoding="utf-8")
    code = _cli(
        monkeypatch, str(source), "--source_lang", "cs", "--backend", "stub", "-o", str(tmp_path / "out"), *cli_flags
    )
    assert code == EXIT_OK

    out = tmp_path / "out"
    cli_xml = (out / translated_filename(name, "en")).read_bytes()
    cli_log = next(out.glob("*_log.csv")).read_text(encoding="utf-8")
    cli_paradata = json.loads(next((out / "paradata").glob("*.json")).read_text(encoding="utf-8"))
    assert not list(out.glob("*.document.json")), "no record without one sent (record schema 2.0)"

    # The command line's --xpaths names the metadata mode; the service's is_alto=false does.
    answer = _service(name, body, **({"is_alto": False} if cli_flags else {}))
    assert answer["filename"] == translated_filename(name, "en")
    assert _canonical(answer["content"].encode("utf-8")) == _canonical(cli_xml)
    assert answer["log_filename"] == next(out.glob("*_log.csv")).name
    assert _rows(answer["log_csv"]) == _rows(cli_log)
    assert "document_json" not in answer
    assert _translations(answer["paradata"]["paradataRecord"]) == _translations(cli_paradata)
    assert "EN" in answer["content"]
    _assert_same_paradata(cli_paradata, answer["paradata"]["paradataRecord"])


#: `config` keys that differ by entry point, by design: the command line's `formats` is the file
#: pattern it scans a folder with; the service takes one upload of any XML.
_ENTRY_POINT_KEYS = {"formats"}


def _distributions(entries: list) -> list:
    """The stored distributions a run read or wrote, by name and SHA-512 (the files of a batch run
    that are not distributions, `stored: false`, are the command line's own)."""
    return sorted((e["name"], e.get("sha512")) for e in entries if e.get("stored", True))


def _assert_same_paradata(cli: dict, service: dict) -> None:
    """One run, two entry points: the same program, settings, parameters, distributions and components
    (atrium-project#84; paradata 3.0)."""
    assert cli["program"] == service["program"] == "translator"
    assert cli["action_status"] == service["action_status"] == "completed"
    strip = lambda cfg: {k: v for k, v in cfg.items() if k not in _ENTRY_POINT_KEYS}  # noqa: E731
    assert strip(cli["config"]) == strip(service["config"])
    # The command line's field list is a file it read (`xpaths_file`); a service call gets the list itself.
    assert {k: v for k, v in cli["parameters"].items() if k != "xpaths_file"} == service["parameters"]
    assert _distributions(cli["inputs"]) == _distributions(service["inputs"])
    assert [n for n, _ in _distributions(cli["outputs"])] == [n for n, _ in _distributions(service["outputs"])]
    assert sorted(c["name"] for c in cli["components"]) == sorted(c["name"] for c in service["components"])
    assert cli["limits"] == service["limits"]


def test_both_sides_detect_the_kind_from_the_root_element(stub, monkeypatch, tmp_path):
    """No mode given: ALTO by its root, a record by any other root, on both sides."""
    assert _service("record.xml", _AMCR)["type"] == "metadata"  # was ALTO by default, and untranslated
    assert _service("scan.xml", _ALTO)["type"] == "alto"  # the name does not decide

    seen = {}

    def fake(**kwargs):
        seen[kwargs["file_path"].name] = kwargs["args"].alto
        return True, 0

    monkeypatch.setattr(main_module, "process_single_file", fake)
    # No mode flag: each file's root decides. The field list comes with the job (D34), never from
    # config.txt, so a record in a run without --xpaths is refused by name and the ALTO page runs.
    (tmp_path / "config.txt").write_text("[DEFAULT]\nformats = xml\nfields = fields.txt\n", encoding="utf-8")
    folder = tmp_path / "mixed"
    folder.mkdir()
    (folder / "record.xml").write_text(_AMCR, encoding="utf-8")
    (folder / "scan.xml").write_text(_ALTO, encoding="utf-8")
    assert _cli(monkeypatch, str(folder), "--source_lang", "cs", "-o", str(tmp_path / "out")) == EXIT_FAILED
    assert seen == {"scan.xml": True}


def test_a_mode_the_caller_names_is_kept(stub, monkeypatch, tmp_path, capsys):
    assert _service("scan.alto.xml", _ALTO, is_alto=False)["type"] == "metadata"

    seen = {}
    monkeypatch.setattr(
        main_module, "process_single_file", lambda **kw: (seen.setdefault("alto", kw["args"].alto), (True, 0))[1]
    )
    record = tmp_path / "record.xml"
    record.write_text(_AMCR, encoding="utf-8")
    assert _cli(monkeypatch, str(record), "--alto", "--formats", "xml", "-o", str(tmp_path / "out")) == EXIT_OK
    assert seen["alto"] is True
    assert "its root element makes it metadata" in capsys.readouterr().out


def test_an_upload_that_is_not_xml_is_refused_when_its_kind_is_asked(stub):
    response = client.post("/translate", files={"file": ("broken.xml", b"<amcr><nazev>", "application/xml")})
    assert response.status_code == 422
    assert response.json().get("cause") == "malformed_xml"


def test_the_record_comes_back_only_when_sent(stub):
    """Record schema 2.0: the translator writes no record of its own, so `include_record` alone
    brings none back; a record sent with the file comes back with nothing added."""
    form = {"source_lang": "cs", "response_format": "json"}
    files = {"file": ("CTX000000003-1.alto.xml", _ALTO.encode("utf-8"), "application/xml")}
    assert "document_json" not in client.post("/translate", files=files, data=form).json()
    asked = client.post("/translate", files=files, data={**form, "include_record": "true"}).json()
    assert "document_json" not in asked
    sent = {"schema_version": "2.0", "record_type": "atrium-document", "doc_id": "CTX000000003", "source": _SOURCE}
    files["document_json"] = ("CTX000000003.document.json", json.dumps(sent).encode(), "application/json")
    assert client.post("/translate", files=files, data=form).json()["document_json"] == sent


def test_include_log_makes_a_multipart_answer_without_a_record(stub):
    response = client.post(
        "/translate",
        files={"file": ("CTX000000003-1.alto.xml", _ALTO.encode("utf-8"), "application/xml")},
        data={"source_lang": "cs", "include_log": "true"},
    )
    assert response.status_code == 200
    assert "multipart/mixed" in response.headers["content-type"]
    assert b'filename="CTX000000003-1_log.csv"' in response.content
    assert b".document.json" not in response.content


def test_fast_align_reaches_the_alto_path(stub, monkeypatch):
    seen = {}

    def fake(**kwargs):
        seen["fast_align"] = kwargs["args"].fast_align
        Path(kwargs["output_file"]).write_text(_ALTO, encoding="utf-8")
        return True, 0

    monkeypatch.setattr(api_module, "process_single_file", fake)
    _service("scan.alto.xml", _ALTO, fast_align=True, include_log=False, include_record=False)
    assert seen["fast_align"] is True


@pytest.mark.parametrize(
    ("schema", "strict", "status", "valid"),
    [
        (_XSD_OK, False, 200, True),
        (_XSD_STRICTER, False, 200, False),
        (_XSD_STRICTER, True, 422, None),
    ],
)
def test_xsd_validation_with_a_deployment_schema(stub, tmp_path, schema, strict, status, valid):
    xsd = tmp_path / "amcr.xsd"
    xsd.write_text(schema, encoding="utf-8")
    api_module.models["xsd_schema"] = load_xsd(str(xsd))
    api_module.models["xsd_info"] = {"file": "amcr.xsd", "sha256": "x", "strict_default": False}
    response = client.post(
        "/translate",
        files={"file": ("record.xml", _AMCR.encode("utf-8"), "application/xml")},
        data={"source_lang": "cs", "response_format": "json", "xsd_strict": str(strict).lower(), "xpaths": _XPATHS},
    )
    assert response.status_code == status, response.text[:400]
    if status == 200:
        assert response.json()["xsd_valid"] is valid
        assert response.headers["X-Atrium-Xsd-Valid"] == str(valid).lower()
        recorded = response.json()["paradata"]["paradataRecord"]["config"]["xsd_validation"]
        assert recorded == {"valid": int(valid), "invalid": [] if valid else ["record"], "strict": False}
    else:
        assert response.json().get("cause") == "xsd_validation_failed"


@pytest.mark.parametrize("field", ["is_alto", "fast_align", "include_record"])
def test_a_query_boolean_that_cannot_be_read_is_refused(stub, field):
    response = client.post(
        f"/translate?{field}=ture",
        files={"file": ("record.xml", _AMCR.encode("utf-8"), "application/xml")},
        data={"source_lang": "cs"},
    )
    assert response.status_code == 422
    assert field in response.text


def test_an_inherited_invalid_record_is_reported(stub):
    baseline = {"schema_version": "1.0", "record_type": "atrium-document", "doc_id": "CTX000000003", "pages": "x"}
    response = client.post(
        "/translate",
        files={
            "file": ("CTX000000003-1.alto.xml", _ALTO.encode("utf-8"), "application/xml"),
            "document_json": ("CTX000000003.document.json", json.dumps(baseline).encode(), "application/json"),
        },
        data={"source_lang": "cs", "response_format": "json"},
    )
    assert response.status_code == 200, response.text[:400]
    assert response.json().get("document_json_schema_error")


def test_dash_o_with_one_file_names_the_translated_file(stub, monkeypatch, tmp_path):
    source = tmp_path / "CTX000000003-1.alto.xml"
    source.write_text(_ALTO, encoding="utf-8")
    target = tmp_path / "result" / "page.xml"
    target.parent.mkdir()
    assert _cli(monkeypatch, str(source), "--source_lang", "cs", "-o", str(target)) == EXIT_OK
    assert target.is_file()  # it used to become a directory named page.xml
    assert b'CONTENT="EN"' in target.read_bytes()


class _MergingStub(StubBackend):
    """Translates a column of five cells with one repeated cell merged: four words for five lines."""

    def translate(self, text, src_lang, tgt_lang="en"):
        return "\n".join("EN:12 76 56 97" if line == "12 76 76 56 97" else f"EN {line}" for line in text.split("\n"))


def test_a_txt_in_a_folder_is_a_url_list_not_xml(stub, monkeypatch, tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "urls.txt").write_text("https://api.aiscr.cz/id/C-TX-201750164\n", encoding="utf-8")
    downloaded = tmp_path / "C-TX-201750164.xml"
    downloaded.write_text(_AMCR, encoding="utf-8")
    monkeypatch.setattr(main_module, "fetch_xml_from_url", lambda url, download_dir: downloaded)
    seen = []
    monkeypatch.setattr(
        main_module, "process_single_file", lambda **kw: (seen.append(kw["file_path"].name), (True, 0))[1]
    )
    code = _cli(monkeypatch, str(folder), "--xpaths", "fields.txt", "--formats", "xml,txt", "-o", str(tmp_path / "out"))
    assert code == EXIT_OK
    assert seen == ["C-TX-201750164.xml"]


def test_a_batch_hands_back_one_record_per_document(stub, monkeypatch, tmp_path):
    """Each document's record goes back under its own name, with nothing added (record schema 2.0)."""
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "A-1.alto.xml").write_text(_ALTO, encoding="utf-8")
    (folder / "B-1.alto.xml").write_text(_ALTO, encoding="utf-8")
    sent = tmp_path / "sent"
    sent.mkdir()
    for doc_id in ("A-1", "B-1"):
        record = {"schema_version": "2.0", "record_type": "atrium-document", "doc_id": doc_id, "source": _SOURCE}
        (sent / f"{doc_id}.document.json").write_text(json.dumps(record), encoding="utf-8")
    records = tmp_path / "records"
    code = _cli(
        monkeypatch,
        str(folder),
        "--alto",
        "--formats",
        "alto.xml",
        "--source_lang",
        "cs",
        "-o",
        str(tmp_path / "out"),
        "--document-json",
        str(sent),
        "--document-json-out",
        str(records),
    )
    assert code == EXIT_OK
    assert sorted(p.name for p in records.glob("*.document.json")) == ["A-1.document.json", "B-1.document.json"]
    for path in records.glob("*.document.json"):
        assert json.loads(path.read_text(encoding="utf-8")) == json.loads(
            (sent / path.name).read_text(encoding="utf-8")
        )


@pytest.mark.parametrize("flag", ["--document-json", "--document-json-out"])
def test_one_record_file_for_a_batch_is_refused(stub, monkeypatch, tmp_path, flag):
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "A-1.alto.xml").write_text(_ALTO, encoding="utf-8")
    record = tmp_path / "one.document.json"
    record.write_text("{}", encoding="utf-8")
    code = _cli(
        monkeypatch, str(folder), "--alto", "--formats", "alto.xml", "-o", str(tmp_path / "out"), flag, str(record)
    )
    assert code == EXIT_USAGE


def test_a_record_without_targets_fails_only_that_file(stub, monkeypatch, tmp_path):
    record = tmp_path / "record.xml"
    record.write_text(_AMCR, encoding="utf-8")
    assert _cli(monkeypatch, str(record), "--source_lang", "cs", "-o", str(tmp_path / "out")) == EXIT_FAILED


def test_both_entry_points_record_the_same_run_keys(stub, monkeypatch):
    args = main_module.argparse.Namespace(
        input_path=Path("a.xml"),
        output=Path("out"),
        source_lang="cs",
        target_lang="en",
        formats="xml",
        alto=False,
        mode_explicit=False,
        backend="lindat",
        xpaths=None,
        xsd=None,
        vocabulary=None,
        output_mode="replace",
    )
    import configparser

    cli_keys = set(main_module._build_paradata_config(args, configparser.ConfigParser()))
    service_keys = set(
        main_module.build_run_config(
            backend_name="lindat",
            translator=stub,
            source_lang="cs",
            target_lang="en",
            mode="detect",
            output_mode="replace",
            allowed_languages=frozenset({"cs", "en"}),
        )
    )
    assert cli_keys == service_keys
    # atrium-project#84 decision 1(c): settings only; no file or folder of the run's.
    assert not {"input_path", "output_dir", "vocabulary", "vocabulary_sha512", "vocabulary_sha256"} & cli_keys


def test_both_entry_points_name_the_vocabulary_and_xsd_as_input_entries(stub, monkeypatch, tmp_path):
    """atrium-project#84 decisions 1(c) and 2: each side's paradata `config` holds settings only; the
    vocabulary and the local XSD are input entries by file name and SHA-512, beside the records (and the
    command line's field list too). `/info` keeps the vocabulary's SHA-256."""
    vocab = tmp_path / "terms" / "vocabulary.csv"
    vocab.parent.mkdir()
    vocab.write_text("source_lemma,target_translation\nhradiště,hillfort\n", encoding="utf-8")
    xsd = tmp_path / "schemas" / "amcr.xsd"
    xsd.parent.mkdir()
    xsd.write_text(_XSD_OK, encoding="utf-8")
    source = tmp_path / "in" / "record.xml"
    source.parent.mkdir()
    source.write_text(_AMCR, encoding="utf-8")
    target = tmp_path / "out" / "record_en.xml"  # -o names the translated file itself

    code = _cli(
        monkeypatch,
        str(source),
        "--source_lang",
        "cs",
        "--xpaths",
        "fields.txt",
        "--vocabulary",
        str(vocab),
        "--xsd",
        str(xsd),
        "-o",
        str(target),
    )
    assert code == EXIT_OK
    cli_record = json.loads(next((target.parent / "paradata").glob("*.json")).read_text(encoding="utf-8"))

    # The service as a deployment runs it: VOCABULARY_PATH and XSD_PATH resolved at startup.
    @asynccontextmanager
    async def _no_lifecycle(state):
        yield

    monkeypatch.setattr(api_module, "VOCABULARY_PATH", str(vocab))
    monkeypatch.setattr(api_module, "XSD_PATH", str(xsd))
    monkeypatch.setattr(api_module, "get_backend", lambda *a, **k: stub)
    monkeypatch.setattr(api_module, "LanguageIdentifier", lambda: None)
    monkeypatch.setattr(api_module, "serve_lifecycle", _no_lifecycle)
    monkeypatch.setattr(api_module._state, "warm", False)
    with TestClient(api_module.app) as live:
        response = live.post(
            "/translate",
            files={"file": ("record.xml", _AMCR.encode("utf-8"), "application/xml")},
            data={"source_lang": "cs", "response_format": "json", "xpaths": _XPATHS},
        )
        info = live.get("/info").json()
    assert response.status_code == 200, response.text[:600]
    service_record = response.json()["paradata"]["paradataRecord"]

    files = {
        "vocabulary": ("vocabulary.csv", hashlib.sha512(vocab.read_bytes()).hexdigest()),
        "xsd": ("amcr.xsd", hashlib.sha512(xsd.read_bytes()).hexdigest()),
    }
    for record in (cli_record, service_record):
        config = record["config"]
        assert not {"input_path", "output_dir", "vocabulary", "vocabulary_sha512"} & set(config)
        assert config["xsd_url"] == "", "a local XSD is a parameter by name and SHA-512, not a setting"
        # atrium-project#84 Q23: parameters by file name and SHA-512, not the action's `object`, so the
        # stored `paradata/metadata-en` reads `metadata` alone.
        for key, (name, sha512) in files.items():
            entry = record["parameters"][key]
            assert entry == {"name": name, "sha512": sha512} and re.fullmatch(r"[0-9a-f]{128}", entry["sha512"])
        assert not {"vocabulary.csv", "amcr.xsd", "fields.txt"} & {e["name"] for e in record["inputs"]}
        assert str(tmp_path) not in json.dumps(record)
    assert cli_record["parameters"]["xpaths_file"]["name"] == "fields.txt", "the command line's field list"
    assert info["vocabulary"]["sha256"] == hashlib.sha256(vocab.read_bytes()).hexdigest()
    assert "sha512" not in info["vocabulary"]


def test_an_xsd_url_is_recorded_as_given():
    """A schema named by URL is no path on the machine that ran the job: it is kept."""
    url = "https://api.aiscr.cz/schema/amcr/2.2/amcr.xsd"
    config = main_module.build_run_config(
        backend_name="lindat",
        translator=StubBackend(),
        source_lang="cs",
        target_lang="en",
        mode="metadata",
        output_mode="replace",
        xsd=url,
        allowed_languages=frozenset({"cs", "en"}),
    )
    assert config["xsd_url"] == url
