"""`docling-import-files PATH --tenant T [--out DIR] [-r] [--reconvert] [--delay S] [--timeout S]
[--threads N] [-v] ...`.

Converts a document, or the documents in a folder, to Markdown with docling (old Office
files, `.ppt` `.doc` `.xls`, through an office converter first: office.py), then uploads
each Markdown file to `POST /admin/documents`. The Markdown goes next to each source, or
under `--out` (keeping subfolders). A Markdown file newer than its source is not converted
again unless `--reconvert`, but is still uploaded (the API answers `up_to_date` when nothing
changed); `.md` files found in the scan are uploaded as they are. `--no-upload` converts only.
`--delay` keeps that many seconds between the end of an upload the server embedded (or that
failed) and the next upload, counting the time spent converting: Voyage's limits are per
minute. An `unchanged` answer embedded nothing, so the next upload does not wait for it.
`--timeout` is how long to wait for the API's answer to one upload (default 600 s: a server
pacing its embedding requests takes minutes on a long document); a file without an answer
in time fails alone, as the server may still be indexing it.

The key is `ADMIN_API_KEY` (environment, then `.env`), never a flag and never printed. The
`source_key` is the Markdown file's name: two files with the same name in one run would
replace each other on the server, so the run refuses to start.

One line per skipped file (a type no step reads), a `converting (n/N)` line when a
conversion starts, one line per file when it is done, then a summary; every line is flushed,
so progress shows through a pipe too; the run ends with every failed file and why (or
`no failures`). A failed file does not stop the run, a failure every
file would share does (wrong key, wrong URL, API unreachable). Prints paths, actions,
statuses and error types only, never document content. `--verbose` also shows docling's
info logs (pipelines, timings). Exit status: 0 all done, 1 some
file failed, 2 the run could not start or was stopped.
"""

import argparse
import logging
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path
from typing import TextIO

from pydantic import SecretStr

from ayo_copilot.config import ImportSettings
from ayo_copilot.docling_import.converter import (
    SPARE_CORES,
    Converter,
    ConverterUnavailableError,
    DoclingConverter,
    default_threads,
    write_markdown,
)
from ayo_copilot.docling_import.office import (
    OfficeConverter,
    OfficeConverterUnavailableError,
    UpgradingConverter,
    find_office_converter,
)
from ayo_copilot.docling_import.plan import (
    LEGACY_SUFFIXES,
    OFFICE_HINT,
    Action,
    Item,
    PlanError,
    Skipped,
    SkipReason,
    plan_import,
)
from ayo_copilot.docling_import.upload import (
    READ_TIMEOUT_SECONDS,
    UploadAbortedError,
    Uploaded,
    Uploader,
    UploadRejectedError,
    api_origin,
)
from ayo_copilot.ingestion.storage import InvalidInputError, normalize_source_key, validate_tenant

PROG = "docling-import-files"
DEFAULT_API_URL = "http://127.0.0.1:8000"
MAX_ERROR_CHARS = 200
CONVERT_KEYS = ("converted", "up to date", "as is", "failed")
UPLOAD_KEYS = ("indexed", "unchanged", "failed", "not attempted")

_say = partial(print, flush=True)


class EmptyMarkdownError(Exception):
    """docling returned no text (a scanned image without OCR text, an empty file)."""


def entrypoint() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    sys.exit(main())


def main(
    argv: Sequence[str] | None = None,
    *,
    make_converter: Callable[[], Converter] | None = None,
    make_uploader: Callable[..., Uploader] = Uploader,
    load_api_key: Callable[[], SecretStr | None] = lambda: ImportSettings().admin_api_key,
    find_office: Callable[[Path | None], OfficeConverter | None] = find_office_converter,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    out, err = stdout or sys.stdout, stderr or sys.stderr
    parser = _parser()
    args = parser.parse_args(argv)
    upload = not args.no_upload
    if upload and args.tenant is None:
        parser.error("--tenant is required to upload (or pass --no-upload)")
    if args.verbose:
        logging.getLogger().setLevel(logging.INFO)

    try:
        office = find_office(args.office_converter)
    except OfficeConverterUnavailableError as error:
        _say(f"{PROG}: --office-converter: {error}", file=err)
        return 2

    try:
        plan = plan_import(
            args.path,
            out_dir=args.out,
            recursive=args.recursive,
            reconvert=args.reconvert,
            legacy=office is not None,
        )
        items = plan.items
        keys = _source_keys(items) if upload else {}
    except PlanError as error:
        _say(f"{PROG}: {error}", file=err)
        return 2
    for skipped in plan.skipped:
        _say(f"{'skipped':<11} {skipped.path} ({_skip_reason(skipped)})", file=out)
    if not items:
        _say(f"{PROG}: no documents found in {args.path}", file=err)
        return 2
    upgrades = office is not None and any(
        item.action is Action.CONVERT and item.source.suffix.lower() in LEGACY_SUFFIXES
        for item in items
    )
    if upgrades:
        assert office is not None
        _say(f"old Office files through {office.name} ({office.path})", file=out)

    if args.dry_run:
        for item in items:
            _say(_describe(item, dry_run=True), file=out)
            if upload:
                _say(f"{'would upload':<11} {item.markdown} as {keys[item]}", file=out)
        return 0

    uploader: Uploader | None = None
    if upload:
        api_key = load_api_key()
        if api_key is None:
            _say(f"{PROG}: ADMIN_API_KEY is not set (environment or .env)", file=err)
            return 2
        uploader = make_uploader(args.api_url, api_key, read_timeout=args.timeout)
        _say(f"uploading to {api_origin(args.api_url)}, tenant {args.tenant}", file=out)

    converter: Converter | None = None
    if any(item.action is Action.CONVERT for item in items):
        try:
            converter = (make_converter or partial(DoclingConverter, threads=args.threads))()
            if upgrades:
                assert office is not None
                converter = UpgradingConverter(converter, office)
        except ConverterUnavailableError as error:
            _say(f"{PROG}: {error}", file=err)
            return 2

    to_convert = sum(item.action is Action.CONVERT for item in items)
    started = 0
    converted: Counter[str] = Counter()
    uploaded: Counter[str] = Counter()
    aborted = False
    # (stage, path, reason) of every failed file, in run order, for the report at the end.
    failures: list[tuple[str, Path, str]] = []
    not_attempted = 0
    # When the last upload that used the embedding provider ended: `--delay` counts from it.
    last_embedded: float | None = None
    try:
        for index, item in enumerate(items):
            if item.action is Action.CONVERT:
                assert converter is not None
                started += 1
                _say(f"{'converting':<11} ({started}/{to_convert}) {item.source} …", file=out)
                try:
                    _convert(converter, item)
                except Exception as error:
                    converted["failed"] += 1
                    reason = _safe_error(error)
                    failures.append(("convert", item.source, reason))
                    _say(f"failed      {item.source} ({reason})", file=out)
                    continue
                converted["converted"] += 1
            else:
                converted[_label(item.action)] += 1
            _say(_describe(item, dry_run=False), file=out)

            if uploader is None:
                continue
            if last_embedded is not None:
                wait = args.delay - (clock() - last_embedded)
                if wait > 0:
                    _say(f"{'waiting':<11} {wait:.1f} s", file=out)
                    sleep(wait)
            try:
                result = uploader.upload(
                    item.markdown, tenant=args.tenant, source_key=keys[item], force=args.force
                )
            except UploadRejectedError as error:
                last_embedded = clock()
                uploaded["failed"] += 1
                failures.append(("upload", item.markdown, _cap(str(error))))
                _say(f"upload failed {item.markdown} ({_cap(str(error))})", file=out)
                continue
            except UploadAbortedError as error:
                uploaded["failed"] += 1
                not_attempted = len(items) - index - 1
                uploaded["not attempted"] += not_attempted
                failures.append(("upload", item.markdown, _cap(str(error))))
                _say(f"upload failed {item.markdown} ({_cap(str(error))})", file=out)
                _say(f"{PROG}: stopped: {_cap(str(error))}", file=err)
                aborted = True
                break
            if result.status == "indexed":
                last_embedded = clock()
            uploaded["indexed" if result.status == "indexed" else "unchanged"] += 1
            _say(_describe_upload(item, result), file=out)
    finally:
        if uploader is not None:
            uploader.close()

    noun = "document" if len(items) == 1 else "documents"
    summary = f"{len(items)} {noun}: {_counts(converted, CONVERT_KEYS)}"
    if upload:
        summary += f"; uploaded: {_counts(uploaded, UPLOAD_KEYS)}"
    if plan.skipped:
        summary += f"; {len(plan.skipped)} skipped"
    _say(summary, file=out)
    _report_failures(failures, not_attempted if aborted else 0, out)
    if aborted:
        return 2
    return 1 if converted["failed"] or uploaded["failed"] else 0


def _report_failures(
    failures: list[tuple[str, Path, str]], not_attempted: int, out: TextIO
) -> None:
    """The run's last lines: every failed file with its stage and reason (the same safe
    reason as its own line), or `no failures`; a long run's failures are easy to miss."""
    if not failures and not not_attempted:
        _say("no failures", file=out)
        return
    noun = "file" if len(failures) == 1 else "files"
    _say(f"{'FAILED':<11} {len(failures)} {noun}:", file=out)
    for stage, path, reason in failures:
        _say(f"  {stage:<9} {path} ({reason})", file=out)
    if not_attempted:
        noun = "file" if not_attempted == 1 else "files"
        _say(f"  {not_attempted} {noun} not attempted (run stopped)", file=out)


def _source_keys(items: list[Item]) -> dict[Item, str]:
    """Each item's `source_key`, as the server will normalize it; clashes are a PlanError."""
    keys: dict[Item, str] = {}
    by_key: dict[str, list[Path]] = {}
    for item in items:
        try:
            key = normalize_source_key(item.markdown.name)
        except InvalidInputError as error:
            raise PlanError(f"{item.markdown}: {error}") from None
        keys[item] = key
        by_key.setdefault(key, []).append(item.markdown)
    clashes = {key: paths for key, paths in by_key.items() if len(paths) > 1}
    if clashes:
        lines = [
            f"  {key}: " + ", ".join(str(p) for p in paths)
            for key, paths in sorted(clashes.items())
        ]
        raise PlanError(
            "these files would replace each other in the knowledge base (same file name):\n"
            + "\n".join(lines)
        )
    return keys


def _convert(converter: Converter, item: Item) -> None:
    text = converter.to_markdown(item.source)
    if not text.strip():
        raise EmptyMarkdownError("no text extracted")
    write_markdown(item.markdown, text)


def _skip_reason(skipped: Skipped) -> str:
    path, suffix = skipped.path, skipped.path.suffix.lower()
    match skipped.reason:
        case SkipReason.UNSUPPORTED:
            return f"unsupported: {suffix}" if suffix else "unsupported: no extension"
        case SkipReason.NO_OFFICE_CONVERTER:
            return OFFICE_HINT
        case SkipReason.NEWER_FORMAT:
            return f"{path.stem}{LEGACY_SUFFIXES[suffix]} present"


def _label(action: Action) -> str:
    return action.value.replace("_", " ")


def _describe(item: Item, *, dry_run: bool) -> str:
    if item.action is Action.CONVERT:
        verb = "would convert" if dry_run else "converted"
        return f"{verb:<11} {item.source} -> {item.markdown}"
    return f"{_label(item.action):<11} {item.markdown}"


def _describe_upload(item: Item, result: Uploaded) -> str:
    if result.status == "indexed":
        chunks = f", {result.chunk_count} chunks" if result.chunk_count is not None else ""
        return f"{'indexed':<11} {item.markdown} ({result.doc_id}{chunks})"
    return f"{'unchanged':<11} {item.markdown} ({result.doc_id}, already indexed)"


def _counts(counts: Counter[str], keys: Sequence[str]) -> str:
    return ", ".join(f"{counts[key]} {key}" for key in keys if counts[key]) or "none"


def _cap(message: str) -> str:
    return message[:MAX_ERROR_CHARS] + "…" if len(message) > MAX_ERROR_CHARS else message


def _safe_error(error: Exception) -> str:
    """The error's type and the first line of its message, capped: no content dump."""
    message = str(error).strip().splitlines()[0] if str(error).strip() else ""
    return f"{type(error).__name__}: {_cap(message)}" if message else type(error).__name__


def _tenant(value: str) -> str:
    try:
        return validate_tenant(value)
    except InvalidInputError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def _delay(value: str) -> float:
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number of seconds: {value!r}") from None
    if not seconds >= 0 or seconds == float("inf"):
        raise argparse.ArgumentTypeError(f"must be 0 or more seconds: {value!r}")
    return seconds


def _timeout(value: str) -> float:
    seconds = _delay(value)
    if seconds == 0:
        raise argparse.ArgumentTypeError(f"must be more than 0 seconds: {value!r}")
    return seconds


def _threads(value: str) -> int:
    try:
        threads = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number of threads: {value!r}") from None
    if threads < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more: {value!r}")
    return threads


def _api_url(value: str) -> str:
    try:
        api_origin(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None
    return value


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Convert documents (PDF, DOCX, PPTX, XLSX, HTML, images, ...) to Markdown"
        " with docling and upload them to the knowledge base.",
    )
    parser.add_argument("path", type=Path, help="a document, or a folder of documents")
    parser.add_argument(
        "--tenant", type=_tenant, help="tenant to upload to (required unless --no-upload)"
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="folder for the Markdown files, keeping subfolders (default: next to each source)",
    )
    parser.add_argument(
        "--recursive", "-r", action="store_true", help="also scan the folder's subfolders"
    )
    parser.add_argument(
        "--reconvert",
        action="store_true",
        help="convert again even when the Markdown is newer than its source",
    )
    parser.add_argument(
        "--api-url",
        type=_api_url,
        default=DEFAULT_API_URL,
        help=f"the AYO API (default: {DEFAULT_API_URL}); the key is ADMIN_API_KEY",
    )
    parser.add_argument(
        "--force", action="store_true", help="ask the API to reindex even unchanged documents"
    )
    parser.add_argument(
        "--delay",
        type=_delay,
        default=0.0,
        metavar="SECONDS",
        help="seconds between an upload that was embedded (or failed) and the next one,"
        " conversion time included (default: 0); for the embedding provider's rate limits",
    )
    parser.add_argument(
        "--timeout",
        type=_timeout,
        default=READ_TIMEOUT_SECONDS,
        metavar="SECONDS",
        help="seconds to wait for the API's answer to one upload (default: %(default)g); a file"
        " without an answer in time fails alone",
    )
    parser.add_argument(
        "--threads",
        type=_threads,
        default=default_threads(),
        metavar="N",
        help=f"threads for docling's models (default: %(default)s, the cores minus {SPARE_CORES})",
    )
    parser.add_argument("--no-upload", action="store_true", help="convert only")
    parser.add_argument(
        "--dry-run", action="store_true", help="show what would be done; write or send nothing"
    )
    parser.add_argument(
        "--office-converter",
        type=Path,
        metavar="PATH",
        help="converter for .ppt/.doc/.xls: OnlyOffice's x2t or LibreOffice's soffice"
        " (default: x2t from OnlyOffice Desktop Editors, else soffice on PATH)",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="also show docling's info logs"
    )
    return parser
