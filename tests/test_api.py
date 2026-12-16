"""
tests/test_api.py
Automated TestClient coverage for the FastAPI service and DoS guards.
"""

import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from service.api import MAX_UPLOAD_BYTES, app

client = TestClient(app)

MULTI_DOT_DOC_ID = "CTX000000001.v2"

_ALTO_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<alto xmlns="http://www.loc.gov/standards/alto/ns-v2#">
  <Layout>
    <Page ID="P1" PHYSICAL_IMG_NR="1" WIDTH="1000" HEIGHT="1000">
      <PrintSpace>
        <TextBlock ID="TB1">
          <TextLine ID="L1">
            <String ID="S1" CONTENT="Dobr\xc3\xbd"/>
            <String ID="S2" CONTENT="den"/>
          </TextLine>
        </TextBlock>
      </PrintSpace>
    </Page>
  </Layout>
</alto>
"""

_RECORD_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<amcr:amcr xmlns:amcr="https://api.aiscr.cz/schema/amcr/2.2/"><amcr:nazev>Dobr\xc3\xbd den</amcr:nazev></amcr:amcr>
"""
#: The field list /translate needs (D34), for the record above.
_FORM = {"xpaths": "//amcr:amcr/amcr:nazev"}


def _parts(response) -> dict:
    """The multipart/mixed /translate response, as {file name: body}."""
    boundary = response.headers["content-type"].split("boundary=", 1)[1].encode()
    parts = {}
    for chunk in response.content.split(b"--" + boundary)[1:-1]:
        head, _, body = chunk.removeprefix(b"\r\n").removesuffix(b"\r\n").partition(b"\r\n\r\n")
        parts[head.split(b'filename="', 1)[1].split(b'"', 1)[0].decode()] = body
    return parts


def _json_part(response) -> dict:
    """The document-record part of the multipart/mixed /translate response."""
    return next(json.loads(body) for name, body in _parts(response).items() if name.endswith(".document.json"))


def test_info_endpoint():
    response = client.get("/info")
    assert response.status_code == 200
    assert "ALTO XML" in response.json()["supported_formats"]


def test_translate_rejects_non_xml():
    response = client.post(
        "/translate", files={"file": ("test.txt", b"dummy content", "text/plain")}, data={"is_alto": "true"}
    )
    # §4.4: a type this endpoint does not read is 415 `unsupported_media_type` (a bare 422
    # before atrium-project#32 round 2; a 400 before that), with the accepted suffix.
    assert response.status_code == 415
    body = response.json()
    assert "Only XML files" in body["detail"]
    assert (body["reason"], body["accepted"]) == ("unsupported_media_type", [".xml"])


def test_translate_refuses_an_unusable_file_name_as_422():
    """A name that cannot become a file (a bare path, over the length cap) stays a 422:
    it is unusable input, not a media type."""
    response = client.post(
        "/translate", files={"file": ("..", b"<alto/>", "application/xml")}, data={"is_alto": "true"}
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "The upload has no usable file name."


def test_translate_upload_size_limit():
    oversized_content = b"x" * (MAX_UPLOAD_BYTES + 1)
    response = client.post(
        "/translate", files={"file": ("large.alto.xml", oversized_content, "application/xml")}, data={"is_alto": "true"}
    )
    assert response.status_code == 413
    assert "File too large" in response.json()["detail"]


@patch("service.api.process_single_file")
@patch("service.api.ParadataLogger.log_component")
def test_translate_logs_components(mock_log_component, mock_process_single_file):
    """Component logging must fire on a successful API translation (M1)."""

    def _write_and_succeed(file_path=None, output_file=None, **kwargs):
        if output_file is not None:
            output_file.write_bytes(b"<alto/>")
        return True, 0

    mock_process_single_file.side_effect = _write_and_succeed

    fake_translator = MagicMock()
    fake_translator.name = "lindat"
    fake_translator.vocabulary = {}
    fake_translator.license_components.return_value = ["lindat_cubbitt"]

    fake_models = {"translator": fake_translator, "identifier": MagicMock()}

    with patch("service.api.models", fake_models):
        valid_xml_content = b"<alto></alto>"
        response = client.post(
            "/translate?source_lang=auto",
            files={"file": ("test.alto.xml", valid_xml_content, "application/xml")},
            data={"is_alto": "true"},
        )

    assert response.status_code == 200
    # fasttext is always logged when source_lang == "auto"
    mock_log_component.assert_any_call("fasttext")
    # At least one backend component must also have been logged
    assert mock_log_component.call_count >= 2, "backend license components should also be logged"


@patch("service.api.process_single_file")
def test_translate_happy_path(mock_process_single_file):
    """Full upload-to-response round-trip verifying HTTP headers and payload."""

    def fake_process(file_path=None, output_file=None, **kwargs):
        if output_file is not None:
            output_file.write_bytes(b"<alto><String CONTENT='translated'/></alto>")
        return True, 0

    mock_process_single_file.side_effect = fake_process

    fake_translator = MagicMock()
    fake_translator.name = "lindat"
    fake_translator.vocabulary = {}
    fake_translator.license_components.return_value = ["lindat_cubbitt"]

    fake_models = {"translator": fake_translator, "identifier": MagicMock()}

    with patch("service.api.models", fake_models):
        valid_xml_content = b"<alto><String CONTENT='original'/></alto>"
        response = client.post(
            "/translate?source_lang=cs&target_lang=en",
            files={"file": ("test.alto.xml", valid_xml_content, "application/xml")},
            data={"is_alto": "true"},
        )

    assert response.status_code == 200
    assert "application/xml" in response.headers["content-type"]
    assert 'attachment; filename="test_en.alto.xml"' in response.headers["content-disposition"]
    assert b"translated" in response.content


def test_translate_real_pipeline_keeps_the_multi_dot_doc_id():
    """
    D3 (atrium-project#10) at the service boundary, driven through the REAL
    process_single_file — every other test in this file mocks it, which is why two defects
    lived here unseen:

    * `f"{file.filename.split('.')[0]}.document.json"` truncated the doc_id at the FIRST dot,
      so an upload named `CTX000000001.v2.alto.xml` was answered with a record the client
      filed under `CTX000000001` while the record inside said `CTX000000001.v2`;
    * the args Namespace carried no `backend`, so `args.backend` raised AttributeError inside
      process_single_file's catch-all and the endpoint answered 500 to every real upload.

    Both are invisible to a test that mocks the very function under test — the same
    structural blindness the review pass recorded as J1 in the alto service.
    """
    baseline = json.dumps(
        {
            "schema_version": "2.0",
            "record_type": "atrium-document",
            "doc_id": MULTI_DOT_DOC_ID,
            "pages": [{"page": "1", "page_index": 1, "quality_score": 0.98}],
        }
    ).encode()

    fake_translator = MagicMock()
    fake_translator.name = "lindat"
    fake_translator.vocabulary = {}
    fake_translator.protected_count = 0
    fake_translator.translate.side_effect = lambda text, *a, **k: f"EN:{text}"
    fake_translator.license_components.return_value = ["lindat_cubbitt"]

    with patch("service.api.models", {"translator": fake_translator, "identifier": MagicMock()}):
        response = client.post(
            "/translate?source_lang=cs&target_lang=en",
            files={
                "file": (f"{MULTI_DOT_DOC_ID}.alto.xml", _ALTO_XML, "application/xml"),
                "document_json": (f"{MULTI_DOT_DOC_ID}.document.json", baseline, "application/json"),
            },
            data={"is_alto": "true"},
        )

    assert response.status_code == 200, response.content[:400]
    assert "multipart/mixed" in response.headers["content-type"]
    assert f'filename="{MULTI_DOT_DOC_ID}.document.json"'.encode() in response.content

    record = _json_part(response)
    # Record schema 2.0: the translator writes nothing into the record; it comes back as sent.
    assert record == json.loads(baseline)
    assert record["doc_id"] == MULTI_DOT_DOC_ID


def test_translate_real_pipeline_accretes_onto_a_seed_keyed_unlike_the_upload():
    """
    (atrium-project#68) An AMČR seed is keyed by the AMČR file id, not by the upload's name.
    alto-postprocess and llm-enrich returned the untouched seed in that case; this endpoint
    names the record after the id it inherits (`record_doc_id`) and hands it back under that
    name. Since record schema 2.0 the record is returned unchanged: the translator writes
    nothing into it.
    """
    seed_id = "C-000000102A"
    seed = json.dumps(
        {
            "schema_version": "2.0",
            "record_type": "atrium-document",
            "doc_id": seed_id,
            "pages": [{"page": "1", "page_index": 1, "quality_score": 0.98}],
        }
    ).encode()

    fake_translator = MagicMock()
    fake_translator.name = "lindat"
    fake_translator.vocabulary = {}
    fake_translator.protected_count = 0
    fake_translator.translate.side_effect = lambda text, *a, **k: f"EN:{text}"
    fake_translator.license_components.return_value = ["lindat_cubbitt"]

    with patch("service.api.models", {"translator": fake_translator, "identifier": MagicMock()}):
        response = client.post(
            "/translate?source_lang=cs&target_lang=en",
            files={
                "file": ("scan.alto.xml", _ALTO_XML, "application/xml"),
                "document_json": ("seed.document.json", seed, "application/json"),
            },
            data={"is_alto": "true"},
        )

    assert response.status_code == 200, response.content[:400]
    assert f'filename="{seed_id}.document.json"'.encode() in response.content

    record = _json_part(response)
    assert record == json.loads(seed)


def _fake_models():
    translator = MagicMock()
    translator.name = "lindat"
    translator.vocabulary = {}
    translator.protected_count = 0
    translator.translate.side_effect = lambda text, *a, **k: f"EN:{text}"
    translator.license_components.return_value = ["lindat_cubbitt"]
    return {"translator": translator, "identifier": MagicMock()}


#: An AMČR seed (atrium-project#71): the file id and the archive's own view of the original.
_AMCR_SEED = {
    "doc_id": "C-000000102A",
    "source": {"sha512": "c" * 128, "filename": "C-000000102A.pdf", "media_type": "application/pdf"},
}


def _translate(response_format=None, seed=_AMCR_SEED):
    files = {"file": ("scan.alto.xml", _ALTO_XML, "application/xml")}
    if seed is not None:
        files["document_json"] = ("seed.document.json", json.dumps(seed).encode(), "application/json")
    data = {"is_alto": "true", **({"response_format": response_format} if response_format else {})}
    with patch("service.api.models", _fake_models()):
        return client.post("/translate?source_lang=cs&target_lang=en", files=files, data=data)


def _assert_the_run_of(record, action):
    """The action passes the shared contract check (paradata 3.0, atrium-project#84). An ALTO
    translation is research use, not a pipeline step: it read the original and stored nothing,
    and the record it was sent comes back unchanged."""
    from atrium_rocrate import action_problems

    assert action_problems(action) == []
    assert record == {**_AMCR_SEED, "schema_version": "2.0", "record_type": "atrium-document"}
    assert [entity["name"] for entity in action["object"]] == ["original"]
    assert "result" not in action


def test_an_amcr_seed_keeps_its_identity_and_the_multipart_form_carries_the_run():
    """The seed's id and source come back unchanged (the translator reads no source), and the
    multipart form gains a fourth part, `paradata.json`: the call's CreateAction."""
    response = _translate()
    assert response.status_code == 200, response.content[:400]
    parts = _parts(response)
    assert list(parts) == [
        "scan_en.alto.xml",
        "C-000000102A.document.json",
        "limits_applied.json",
        "paradata.json",
    ]
    assert b"Content-Type: application/ld+json" in response.content
    record = json.loads(parts["C-000000102A.document.json"])
    assert record["doc_id"] == _AMCR_SEED["doc_id"] and record["source"] == _AMCR_SEED["source"]
    _assert_the_run_of(record, json.loads(parts["paradata.json"]))


def test_a_json_response_carries_the_run_and_a_bare_xml_one_does_not():
    body = _translate("json").json()
    _assert_the_run_of(body["document_json"], body["paradata"])

    body = _translate("json", seed=None).json()
    assert "document_json" not in body
    assert "result" not in body["paradata"]

    response = _translate(seed=None)
    assert response.headers["content-type"].startswith("application/xml")
    assert b"CreateAction" not in response.content


# ──────────────────────────────────────────────────────────────────────────────
# Metadata mode through the API (issue #46)
#
# Every /translate test above either mocks process_single_file or passes
# is_alto=true, so no test had ever driven the endpoint's metadata path. That gap
# hid two defects at once: the handler passed a hard-coded empty XPath list to
# process_single_file, and `is_alto` was bound from the query string while every
# caller in this file sends it in the multipart body. Together they meant
# `is_alto=false` produced HTTP 200 and an untranslated document — the worst
# possible answer, because a caller cannot distinguish it from success.
# ──────────────────────────────────────────────────────────────────────────────

_AMCR_NS = "https://api.aiscr.cz/schema/amcr/2.2/"
_AMCR_XML = f"""<?xml version="1.0" encoding="utf-8"?>
<amcr:amcr xmlns:amcr="{_AMCR_NS}">
  <amcr:lokalita>
    <amcr:chranene_udaje>
      <amcr:nazev>Davle - kultovni areal</amcr:nazev>
    </amcr:chranene_udaje>
  </amcr:lokalita>
</amcr:amcr>
""".encode()

_AMCR_XPATH = "//amcr:amcr/amcr:lokalita/amcr:chranene_udaje/amcr:nazev"


def _metadata_translator():
    translator = MagicMock()
    translator.name = "lindat"
    translator.vocabulary = {}
    translator.protected_count = 0
    translator.translate.side_effect = lambda text, *a, **k: f"EN:{text}"
    translator.license_components.return_value = ["lindat_cubbitt"]
    return translator


def test_translate_metadata_mode_actually_translates():
    """The assertion that would have caught both defects.

    `is_alto` is sent in the BODY, the way every other caller in this file sends it,
    and the response must come back with the field translated rather than echoed.
    """
    models_patch = {"translator": _metadata_translator(), "identifier": MagicMock()}
    with patch("service.api.models", models_patch):
        response = client.post(
            "/translate",
            files={"file": ("C-L000000103.xml", _AMCR_XML, "application/xml")},
            data={"is_alto": "false", "source_lang": "cs", "xpaths": _AMCR_XPATH},
        )

    assert response.status_code == 200, response.content[:400]
    assert b"EN:Davle - kultovni areal" in response.content, "metadata mode must translate"
    assert b"<amcr:nazev>Davle" not in response.content, "replace mode must not keep the source"


@pytest.mark.parametrize("xpaths", [None, "", "  \n# a comment only\n"])
def test_translate_metadata_mode_refuses_without_a_field_list(xpaths):
    """The field list comes with the request (D34): without one, a 422 that names the field,
    never a 200 with an unchanged document, and never a default list."""
    models_patch = {"translator": _metadata_translator(), "identifier": MagicMock()}
    data = {"is_alto": "false", **({"xpaths": xpaths} if xpaths is not None else {})}
    with patch("service.api.models", models_patch):
        response = client.post(
            "/translate",
            files={"file": ("C-L000000103.xml", _AMCR_XML, "application/xml")},
            data=data,
        )

    assert response.status_code == 422
    assert "`xpaths`" in response.json()["detail"], "the error must name the field to send"
    assert response.json()["cause"] == "missing_xpaths"


@pytest.mark.parametrize("bad_xpath", ["//amcr:popis[", "//tei:TEI"])
def test_translate_refuses_an_xpath_that_cannot_be_evaluated(bad_xpath):
    """D13: a field the list names but no record can answer would come back untranslated with a 200."""
    models_patch = {"translator": _metadata_translator(), "identifier": MagicMock()}
    with patch("service.api.models", models_patch):
        response = client.post(
            "/translate",
            files={"file": ("C-L000000103.xml", _AMCR_XML, "application/xml")},
            data={"is_alto": "false", "xpaths": f"//amcr:amcr/amcr:dokument/amcr:popis\n{bad_xpath}"},
        )

    assert response.status_code == 422
    assert response.json()["cause"] == "invalid_xpaths"
    assert bad_xpath in response.json()["detail"]


def test_the_field_list_and_the_distributions_are_in_the_paradata():
    """The record-level job (contract §6): `metadata` in, `metadata-en` out, by SHA-512; the field
    list is a parameter, and no field text reaches the paradata (D34)."""
    import hashlib

    from atrium_rocrate import action_problems

    with patch("service.api.models", {"translator": _metadata_translator(), "identifier": MagicMock()}):
        response = client.post(
            "/translate",
            files={"file": ("C-L000000103.xml", _AMCR_XML, "application/xml")},
            data={"is_alto": "false", "source_lang": "cs", "xpaths": _AMCR_XPATH, "response_format": "json"},
        )
    assert response.status_code == 200, response.text[:400]
    body = response.json()
    action = body["paradata"]
    assert action_problems(action) == []
    (read,) = action["object"]
    (written,) = action["result"]
    assert (read["name"], read["sha512"]) == ("metadata", hashlib.sha512(_AMCR_XML).hexdigest())
    assert (written["name"], written["sha512"]) == (
        "metadata-en",
        hashlib.sha512(body["content"].encode("utf-8")).hexdigest(),
    )
    assert action["paradataRecord"]["parameters"]["xpaths"] == [_AMCR_XPATH]
    assert "Davle" not in json.dumps(action), "no field text in the paradata"


def test_translate_alto_mode_is_unaffected_by_missing_xpaths():
    """ALTO needs no XPaths, so a missing fields file must not refuse ALTO work."""
    translator = _metadata_translator()
    with patch("service.api.models", {"translator": translator, "identifier": MagicMock()}):
        response = client.post(
            "/translate?source_lang=cs",
            files={"file": ("page.alto.xml", _ALTO_XML, "application/xml")},
            data={"is_alto": "true"},
        )
    assert response.status_code == 200, response.content[:400]


def test_translate_append_mode_keeps_the_source_field():
    """The #46 switch, end to end through the service."""
    models_patch = {"translator": _metadata_translator(), "identifier": MagicMock()}
    with patch("service.api.models", models_patch):
        response = client.post(
            "/translate",
            files={"file": ("C-L000000103.xml", _AMCR_XML, "application/xml")},
            data={"is_alto": "false", "source_lang": "cs", "output_mode": "append", "xpaths": _AMCR_XPATH},
        )

    assert response.status_code == 200, response.content[:400]
    body = response.content
    assert b"Davle - kultovni areal" in body, "the Czech must survive"
    assert b"EN:Davle - kultovni areal" in body, "the English must be added"
    assert b'xml:lang="en"' in body, "the added half must be labelled"


def test_is_alto_is_honoured_from_the_query_string_too():
    """Both call shapes must keep working — callers in this repo are split between them."""
    models_patch = {"translator": _metadata_translator(), "identifier": MagicMock()}
    with patch("service.api.models", models_patch):
        response = client.post(
            "/translate?is_alto=false&source_lang=cs",
            files={"file": ("C-L000000103.xml", _AMCR_XML, "application/xml")},
            data={"xpaths": _AMCR_XPATH},
        )
    assert response.status_code == 200, response.content[:400]
    assert b"EN:Davle - kultovni areal" in response.content


def test_the_backend_components_are_in_the_paradata():
    """The backend's components are on the logger when the call's paradata are built, each with
    its own terms (paradata 3.0, atrium-project#84): no licence is computed from them."""

    def _write_output(input_path, output_path, *args, **kwargs):
        output_path.write_bytes(b"<alto/>")

    translator = MagicMock()
    translator.name = "lindat"
    translator.vocabulary = {}
    translator.protected_count = 0
    translator.license_components.return_value = ["lindat_cubbitt"]

    with (
        patch("service.api.models", {"translator": translator, "identifier": None}),
        patch("main.process_alto_xml", side_effect=_write_output),
    ):
        response = client.post(
            "/translate?source_lang=cs&target_lang=en",
            files={"file": ("page.alto.xml", b"<alto/>", "application/xml")},
            data={"is_alto": "true", "response_format": "json"},
        )

    assert response.status_code == 200, response.text
    record = response.json()["paradata"]["paradataRecord"]
    assert {"name": "lindat_cubbitt", "license": "CC BY-NC-SA 4.0"}.items() <= next(
        c for c in record["components"] if c["name"] == "lindat_cubbitt"
    ).items()
    assert not {"license", "license_url", "license_detail"} & set(record)


# ── VOCABULARY_PATH (translator#4) ────────────────────────────────────────────


def test_unset_vocabulary_path_loads_none():
    from service.api import _resolve_vocabulary

    assert _resolve_vocabulary("") == (None, None)
    assert _resolve_vocabulary("   ") == (None, None)


def test_vocabulary_path_is_checked_and_described(tmp_path):
    import hashlib

    from service.api import _resolve_vocabulary

    vocab = tmp_path / "vocabulary.csv"
    vocab.write_text(
        "source_lemma,target_translation,source,source_id,uri,description\n"
        "kostel,church,amcr,HES-000021,https://api.aiscr.cz/id/HES-000021,A building for worship.\n"
        "hrob,grave,teater,77,https://teater.aiscr.cz/id/77,\n",
        encoding="utf-8",
    )
    path, info = _resolve_vocabulary(str(vocab))
    assert path == vocab
    assert info == {
        "file": "vocabulary.csv",
        "terms": 2,
        "with_description": 1,
        "sha256": hashlib.sha256(vocab.read_bytes()).hexdigest(),
    }


def test_shipped_vocabulary_resolves_against_the_repo_root():
    from service.api import _resolve_vocabulary

    path, info = _resolve_vocabulary("data_samples/vocabulary.csv")
    assert path.is_file() and info["terms"] > 1000


@pytest.mark.parametrize("content", [None, "source_lemma,target_translation\n"])
def test_unusable_vocabulary_path_stops_startup(tmp_path, content):
    from service.api import _resolve_vocabulary

    vocab = tmp_path / "vocabulary.csv"
    if content is not None:
        vocab.write_text(content, encoding="utf-8")
    with pytest.raises(RuntimeError, match="VOCABULARY_PATH"):
        _resolve_vocabulary(str(vocab))


def test_a_vocabulary_that_cannot_be_read_stops_startup(tmp_path):
    """D13: only an empty result was refused, so a file with a bad byte in row 3 started the service
    with rows 1 and 2 after a warning."""
    from service.api import _resolve_vocabulary

    vocab = tmp_path / "vocabulary.csv"
    vocab.write_bytes("source_lemma,target_translation\nkostel,church\n".encode() + b"hrob,gr\xe1ve\n")
    with pytest.raises(RuntimeError, match="VOCABULARY_PATH.*cannot be read"):
        _resolve_vocabulary(str(vocab))


def test_info_reports_the_vocabulary_in_use():
    vocabulary = {"file": "vocabulary.csv", "terms": 2, "with_description": 1, "sha256": "0" * 64}
    with patch("service.api.models", {"vocabulary_info": vocabulary}):
        assert client.get("/info").json()["vocabulary"] == vocabulary
    with patch("service.api.models", {}):
        assert client.get("/info").json()["vocabulary"] is None


# ──────────────────────────────────────────────────────────────────────────────
# The document's job crate (atrium-project#84 Q23)
# ──────────────────────────────────────────────────────────────────────────────


def _job_with_an_earlier_step():
    """A job crate already holding ocr-postprocess's run, as the record builder would return it."""
    import atrium_rocrate as rc

    return rc.put_block(rc.job_crate("C-000000102A"), "ocr-postprocess", [rc._sample_paradata()[0]])


def _translate_with_job(job_bytes, response_format=None, seed=_AMCR_SEED):
    files = {
        "file": ("scan.xml", _RECORD_XML, "application/xml"),
        "paradata_job": ("C-000000102A.job.json", job_bytes, "application/json"),
    }
    if seed is not None:
        files["document_json"] = ("seed.document.json", json.dumps(seed).encode(), "application/json")
    data = {**_FORM, **({"response_format": response_format} if response_format else {})}
    with patch("service.api.models", _fake_models()):
        return client.post("/translate?source_lang=cs&target_lang=en", files=files, data=data)


def test_a_json_answer_returns_the_job_crate_with_the_run_in_the_translators_block():
    import atrium_rocrate as rc

    job = _job_with_an_earlier_step()
    body = _translate_with_job(rc.to_json(job).encode(), "json").json()
    assert sorted(rc.blocks_of(body["paradata_job"])) == ["ocr-postprocess", "translator"]
    assert rc.check_update(job, body["paradata_job"], "translator") == []
    (run,) = rc.blocks_of(body["paradata_job"])["translator"]
    assert run["run_uuid"] == body["paradata"]["@id"]


def test_the_multipart_answer_carries_the_job_crate_as_its_last_part():
    import atrium_rocrate as rc

    job = _job_with_an_earlier_step()
    parts = _parts(_translate_with_job(rc.to_json(job).encode()))
    assert list(parts)[-2:] == ["paradata.json", "paradata-job.json"]
    assert rc.check_update(job, json.loads(parts["paradata-job.json"]), "translator") == []


def test_a_bare_xml_answer_cannot_carry_the_job_crate_and_a_bad_one_is_refused():
    import atrium_rocrate as rc

    response = _translate_with_job(rc.to_json(_job_with_an_earlier_step()).encode(), seed=None)
    assert response.status_code == 422 and response.json()["reason"] == "invalid_paradata_job"
    response = _translate_with_job(b"{not json", "json")
    assert response.status_code == 422 and response.json()["reason"] == "invalid_paradata_job"
