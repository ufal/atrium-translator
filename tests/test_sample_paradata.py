"""The shipped sample outputs match their paradata, byte for byte (atrium-project#16, #84).

`data_samples/README.md` promises that every sample output matches the SHA-512 its run's paradata name it by. A
copy that converts line ends breaks that silently: on 2026-12-01 the three ct2 `_log.csv` files were committed with
LF where the run wrote CRLF, and 3 of the 10 entries in their paradata named no file. `.gitattributes` keeps git
itself from converting them (`-text`); this test catches any other route, before the samples reach a release.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SAMPLES = REPO / "data_samples"
RECORDS = sorted(SAMPLES.glob("*_translated_files/*/paradata/*_translator.json"))


def _sha512(path: Path) -> str:
    return hashlib.sha512(path.read_bytes()).hexdigest()


def _known_files(folder: Path) -> dict:
    """The files a sample run may name: its outputs, the inputs, the vocabulary and the example field list."""
    files = [p for p in folder.iterdir() if p.is_file()]
    files += [p for p in (SAMPLES / "my_documents").iterdir() if p.is_file()]
    files += [SAMPLES / "vocabulary.csv", REPO / "amcr-fields.example.txt"]
    return {_sha512(p): p.name for p in files if p.is_file()}


def test_every_sample_folder_has_its_paradata():
    folders = sorted(p.parent for p in SAMPLES.glob("*_translated_files/*/paradata"))
    assert folders, "no sample paradata found"
    assert len(RECORDS) == len(folders), "each sample folder holds exactly one run's paradata"


@pytest.mark.parametrize("record", RECORDS, ids=lambda p: f"{p.parent.parent.parent.name}/{p.parent.parent.name}")
def test_every_entry_names_a_shipped_file(record):
    run = json.loads(record.read_text(encoding="utf-8"))
    known = _known_files(record.parent.parent)
    missing = [(e["name"], e["sha512"][:12]) for e in run["inputs"] + run["outputs"] if e["sha512"] not in known]
    assert not missing, f"{record.name}: no shipped file has these SHA-512s (line ends converted?): {missing}"


@pytest.mark.parametrize("record", RECORDS, ids=lambda p: f"{p.parent.parent.parent.name}/{p.parent.parent.name}")
def test_every_shipped_output_is_named(record):
    """No output file in the folder that the run's paradata do not name, translated documents and logs alike."""
    run = json.loads(record.read_text(encoding="utf-8"))
    named = {e["sha512"] for e in run["outputs"]}
    folder = record.parent.parent
    outputs = [p for p in folder.iterdir() if p.is_file() and (p.name.endswith("_log.csv") or "_en." in p.name)]
    unnamed = [p.name for p in outputs if _sha512(p) not in named]
    if folder.name == "alto":
        # The ALTO run's paradata name its log only (research use, not a pipeline step; atrium-project#84).
        unnamed = [n for n in unnamed if not n.endswith(".alto.xml")]
    assert not unnamed, f"{record.name}: outputs the paradata do not name: {unnamed}"
