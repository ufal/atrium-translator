#!/usr/bin/env python3
"""Zero-dependency client for the ATRIUM Translator API (release 2.0.1-beta).

Uploads AMČR metadata records (or, for research, ALTO pages) to a running instance of the FastAPI
service in `service/api.py` and saves the translated XML the server returns (local server by default,
remote via --base-url or the ATRIUM_TR_URL env variable). A metadata record needs the job's field list,
one XPath per line (--xpaths): the service has no default list and refuses a metadata call without one.
The root element decides the mode unless --alto or --metadata names it.

Only the Python 3 standard library is used - no pip installs required.

Usage:
    python3 scripts/atrium_translate.py record.xml --xpaths fields.txt --source-lang cs
    python3 scripts/atrium_translate.py page.alto.xml --target-lang de -o out.xml   # ALTO, research use
    python3 scripts/atrium_translate.py record.xml --xpaths fields.txt -o -          # XML to stdout
    python3 scripts/atrium_translate.py --info

    # A record sent with the file comes back unchanged (since record schema 2.0 the translator writes
    # nothing into it), beside the XML in a multipart/mixed response
    python3 scripts/atrium_translate.py record.xml --xpaths fields.txt --document-json in.document.json \
        --document-json-out-file out.document.json

Exit codes:
    0 - success
    1 - client-side error (bad arguments, unreadable file)
    2 - server unreachable (connection refused / timeout)
    3 - server-side error (HTTP 4xx/5xx)
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Optional

DEFAULT_BASE_URL = os.environ.get("ATRIUM_TR_URL", "http://localhost:8000")
MAX_UPLOAD_MB = 50  # mirrors the server's MAX_UPLOAD_MB default
RETRY_STATUS = {502, 503, 504}
# A 502 is retried only with one of these reasons (atrium_service.REASON_CODES); without one,
# `detail` names a cause that a retry does not change (atrium-nlp-enrich#41).
RETRY_502_REASONS = {"upstream_unavailable"}
RETRY_ATTEMPTS = 3
RETRY_WAIT_S = 10


def build_multipart(files: dict, fields: Optional[dict] = None) -> tuple[bytes, str]:
    """Encode text fields and one or more files as multipart/form-data using only the stdlib.

    `files` maps the form field name to a `Path` (e.g. `{"file": record.xml, "document_json": record.json}`);
    `fields` maps a form field name to its text (e.g. `{"xpaths": "...one XPath per line..."}`).
    """
    boundary = uuid.uuid4().hex
    lines = []
    for field_name, value in (fields or {}).items():
        lines.append(f"--{boundary}".encode())
        lines.append(f'Content-Disposition: form-data; name="{field_name}"'.encode())
        lines.append(b"")
        lines.append(str(value).encode("utf-8"))
    for field_name, file_path in files.items():
        content_type = b"Content-Type: application/json" if field_name == "document_json" else b"Content-Type: application/xml"
        lines.append(f"--{boundary}".encode())
        lines.append(
            f'Content-Disposition: form-data; name="{field_name}"; filename="{file_path.name}"'.encode()
        )
        lines.append(content_type)
        lines.append(b"")
        lines.append(file_path.read_bytes())
    lines.append(f"--{boundary}--".encode())
    lines.append(b"")
    body = b"\r\n".join(lines)
    return body, f"multipart/form-data; boundary={boundary}"


def is_retryable(status: int, body: str) -> bool:
    """A 503/504 is. A 502 in the service's error body is retried only with a reason in
    RETRY_502_REASONS; a 502 without that body came from a proxy in front of the service and is."""
    if status != 502:
        return True
    try:
        error = json.loads(body)
    except ValueError:
        return True  # not the service's answer: a proxy or gateway page
    if not isinstance(error, dict) or "reason" not in error:
        return True
    return error["reason"] in RETRY_502_REASONS


def http_request(url: str, data: bytes = None, content_type: str = None, timeout: int = 900):
    """POST (or GET when data is None); returns (bytes, headers), retrying 502/503/504."""
    last_error = None
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        request = urllib.request.Request(url, data=data, method="POST" if data else "GET")
        if content_type:
            request.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read(), dict(response.headers)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            if e.code in RETRY_STATUS and attempt < RETRY_ATTEMPTS and is_retryable(e.code, detail):
                print(
                    f"[retry {attempt}/{RETRY_ATTEMPTS}] HTTP {e.code}, waiting {RETRY_WAIT_S}s...",
                    file=sys.stderr,
                )
                time.sleep(RETRY_WAIT_S)
                last_error = f"HTTP {e.code}: {detail}"
                continue
            print(f"Server error - HTTP {e.code}: {detail}", file=sys.stderr)
            sys.exit(3)
        except (urllib.error.URLError, TimeoutError) as e:
            print(
                f"Cannot reach the API at {url} ({e}).\nIs the server running? Start it with: bash scripts/server.sh",
                file=sys.stderr,
            )
            sys.exit(2)
    print(f"Server error after {RETRY_ATTEMPTS} attempts - {last_error}", file=sys.stderr)
    sys.exit(3)


def attachment_name(headers: dict, fallback: str) -> str:
    """Extract the filename from a Content-Disposition header."""
    disposition = headers.get("Content-Disposition") or headers.get("content-disposition") or ""
    match = re.search(r'filename="?([^";]+)"?', disposition)
    return match.group(1) if match else fallback


#: The parts of `/translate`'s multipart/mixed answer that are not the record (also application/json).
LIMITS_PART = "limits_applied.json"
PARADATA_PART = "paradata.json"


def split_multipart_mixed(content: bytes, content_type: str) -> "list[tuple[str, str, bytes]]":
    """Split a `multipart/mixed` response body into [(content_type, filename, bytes)], in order.

    `/translate` answers so when a record (or the translation log) was asked for: the XML, the record,
    the log, `limits_applied.json` and `paradata.json`, each with a Content-Disposition filename. The
    record and the limits notes are both `application/json`, so parts are told apart by filename.
    Returns [] if `content_type` is not multipart/mixed.
    """
    match = re.search(r'boundary="?([^";]+)"?', content_type or "")
    if not match:
        return []
    boundary = ("--" + match.group(1)).encode()
    parts = []
    for chunk in content.split(boundary)[1:-1]:
        chunk = chunk.strip(b"\r\n")
        if not chunk:
            continue
        header_blob, _, body = chunk.partition(b"\r\n\r\n")
        headers = {}
        for line in header_blob.decode("utf-8", errors="replace").splitlines():
            if ":" in line:
                key, _, value = line.partition(":")
                headers[key.strip()] = value.strip()
        ctype = headers.get("Content-Type", "").split(";")[0].strip()
        fname = attachment_name(headers, fallback=f"part.{ctype.split('/')[-1]}")
        parts.append((ctype, fname, body.rstrip(b"\r\n")))
    return parts


def translate_file(
    base_url: str,
    path: Path,
    source_lang: str,
    target_lang: str,
    is_alto: Optional[bool],
    document_json: Optional[Path] = None,
    xpaths: Optional[str] = None,
    fast_align: bool = False,
):
    """Upload one XML (and an optional record, and the field list) to POST /translate.

    Returns (xml_bytes, server_filename, record_bytes_or_None, paradata_bytes_or_None).
    """
    if path.suffix.lower() != ".xml":
        print(f"Skipping {path}: only .xml files are supported", file=sys.stderr)
        return None, None, None, None
    size = path.stat().st_size
    if size > MAX_UPLOAD_MB * 1024 * 1024:
        print(
            f"Skipping {path}: {size} bytes exceeds the {MAX_UPLOAD_MB} MB server upload limit - "
            "split the document first",
            file=sys.stderr,
        )
        return None, None, None, None

    params = {"source_lang": source_lang, "target_lang": target_lang}
    if is_alto is not None:  # unset: the root element decides
        params["is_alto"] = str(is_alto).lower()
    if fast_align:  # ALTO only: placement by word count rather than a refusal
        params["fast_align"] = "true"
    query = urllib.parse.urlencode(params)
    files = {"file": path}
    if document_json is not None:
        files["document_json"] = document_json
    body, content_type = build_multipart(files, {"xpaths": xpaths} if xpaths else None)
    content, headers = http_request(f"{base_url}/translate?{query}", data=body, content_type=content_type)

    response_type = headers.get("Content-Type") or headers.get("content-type") or ""
    if response_type.startswith("multipart/mixed"):
        parts = split_multipart_mixed(content, response_type)
        xml_name, xml_bytes = next(((n, b) for t, n, b in parts if t == "application/xml"), (None, None))
        record = next(
            (b for t, n, b in parts if t == "application/json" and n not in (LIMITS_PART, PARADATA_PART)), None
        )
        paradata = next((b for t, n, b in parts if n == PARADATA_PART), None)
        fallback = f"{path.stem}_{target_lang}{path.suffix}"
        return xml_bytes, (xml_name or fallback), record, paradata

    fallback = f"{path.stem}_{target_lang}{path.suffix}"
    return content, attachment_name(headers, fallback), None, None


class UsageParser(argparse.ArgumentParser):
    """argparse exits 2 on a usage error; the client contract keeps 2 for "server unreachable"."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        sys.exit(1)


def main() -> None:
    parser = UsageParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", help="AMČR metadata record(s), or ALTO page(s) for research, to translate")
    parser.add_argument(
        "--base-url", default=DEFAULT_BASE_URL, help=f"API base URL (default: {DEFAULT_BASE_URL}, env: ATRIUM_TR_URL)"
    )
    parser.add_argument(
        "--source-lang", default="auto", help="source language ISO code, or 'auto' for detection (default: auto)"
    )
    parser.add_argument("--target-lang", default="en", help="target language ISO code (default: en)")
    alto_group = parser.add_mutually_exclusive_group()
    alto_group.add_argument(
        "--alto", dest="alto", action="store_const", const=True, default=None, help="treat input as ALTO (research use)"
    )
    alto_group.add_argument(
        "--metadata",
        "--no-alto",
        dest="alto",
        action="store_const",
        const=False,
        help="treat input as a metadata record (default: the root element decides)",
    )
    parser.add_argument(
        "--fast-align",
        action="store_true",
        help="ALTO only: place a line's words by word count when its own translation cannot place them "
        "(default: the server refuses the page, 422 limit_exceeded)",
    )
    parser.add_argument(
        "--xpaths",
        type=Path,
        metavar="FILE",
        help="the job's field list for a metadata record: one XPath per line (AMČR sends its own; the service has "
        "no default list and refuses a metadata call without one)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        metavar="FILE",
        help="output path for the translated XML ('-' for stdout); only with a single input file. "
        "Default: save next to the current directory under the server-proposed name",
    )
    parser.add_argument("--info", action="store_true", help="print service capabilities and limits, then exit")
    parser.add_argument(
        "--document-json",
        metavar="PATH",
        help="a record sent with the file; it comes back unchanged (record schema 2.0: the translator writes "
        "nothing into it); requires exactly one input file",
    )
    parser.add_argument(
        "--document-json-out-file",
        metavar="PATH",
        help="save the returned document_json record to PATH (default: next to the XML output, "
        "using the server-proposed name)",
    )
    parser.add_argument(
        "--paradata-out",
        metavar="PATH",
        help="save the call's paradata (its Process Run Crate CreateAction) to PATH; the service returns them "
        "beside a record, so this requires --document-json",
    )
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")

    if args.info:
        content, _ = http_request(f"{base_url}/info", timeout=60)
        print(json.dumps(json.loads(content.decode("utf-8")), indent=2))
        return

    if not args.files:
        parser.error("no input files given (or use --info)")
    if args.output and len(args.files) != 1:
        parser.error("-o/--output requires exactly one input file")

    document_json_path = None
    if args.document_json:
        if len(args.files) != 1:
            parser.error("--document-json accretes onto a single document; pass exactly one input file")
        document_json_path = Path(args.document_json)
        if not document_json_path.is_file():
            print(f"--document-json file not found: {document_json_path}", file=sys.stderr)
            sys.exit(1)
    if args.document_json_out_file and document_json_path is None:
        parser.error("--document-json-out-file requires --document-json (the translator returns a record only when sent one)")
    if args.paradata_out and document_json_path is None:
        parser.error("--paradata-out requires --document-json (the paradata come back beside the record)")
    if args.alto is False and args.xpaths is None:
        parser.error("--metadata needs --xpaths: the field list comes with each job")
    xpaths_text = None
    if args.xpaths is not None:
        if not args.xpaths.is_file():
            print(f"--xpaths file not found: {args.xpaths}", file=sys.stderr)
            sys.exit(1)
        xpaths_text = args.xpaths.read_text(encoding="utf-8")

    paths = [Path(f) for f in args.files]
    missing = [p for p in paths if not p.is_file()]
    if missing:
        print(f"File(s) not found: {', '.join(str(p) for p in missing)}", file=sys.stderr)
        sys.exit(1)

    produced = 0
    for path in paths:
        content, out_name, record, paradata = translate_file(
            base_url,
            path,
            source_lang=args.source_lang,
            target_lang=args.target_lang,
            is_alto=args.alto,
            document_json=document_json_path,
            xpaths=xpaths_text,
            fast_align=args.fast_align,
        )
        if content is None:
            continue
        if args.output == "-":
            sys.stdout.write(content.decode("utf-8", errors="replace"))
        else:
            out_path = Path(args.output) if args.output else Path(out_name)
            out_path.write_bytes(content)
            print(f"Translated XML saved to {out_path}")
        if record is not None:
            record_path = Path(args.document_json_out_file) if args.document_json_out_file else Path(
                f"{path.stem}.document.json"
            )
            record_path.write_bytes(record)  # as returned: the record's bytes, and so its SHA-512, are kept
            print(f"Document JSON record written to {record_path}")
        if args.paradata_out and paradata is not None:
            Path(args.paradata_out).write_bytes(paradata)
            print(f"Paradata written to {args.paradata_out}")
        produced += 1

    if not produced:
        print("No results produced.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
