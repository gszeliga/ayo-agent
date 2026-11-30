"""Turning one document into Markdown: the `Converter` protocol and its docling version.

docling is an optional dependency group (`uv sync --group convert`): it brings torch,
onnxruntime and the models, which the API never needs. It is imported only when a run
converts.
"""

import os
import stat
import tempfile
from pathlib import Path
from typing import Protocol

INSTALL_HINT = "docling or onnxruntime is not installed: run `uv sync --group convert`"
# Cores left to the rest of the machine (the API server, the desktop) by default.
SPARE_CORES = 4
# RapidOCR's runtime. Same PP-OCRv6 model as torch (docling's pick when onnxruntime is
# missing), the same Markdown on the samples, ~1.4x faster on CPU (2026-11-30).
OCR_BACKEND = "onnxruntime"


def default_threads() -> int:
    """docling's threads unless `--threads`: every core but `SPARE_CORES`, at least one."""
    return max(1, (os.cpu_count() or 1) - SPARE_CORES)


class Converter(Protocol):
    def to_markdown(self, source: Path) -> str:
        """The document's Markdown; raises on a document it cannot convert."""
        ...


class ConverterUnavailableError(Exception):
    """docling or onnxruntime is missing; the message says how to install it."""


class DoclingConverter:
    """docling with its defaults (images as `<!-- image -->` placeholders, no picture export),
    except that the text found inside pictures is kept.

    docling labels a scanned slide, a diagram or a screenshot as a picture; its OCR reads
    the text in it, but `export_to_markdown()` leaves picture text out by default, so a
    scanned slide deck came out as placeholders only. `traverse_pictures=True` keeps that
    text, after the picture's placeholder.

    Speed: `threads` for docling's models (its own default is 4) and RapidOCR on
    `OCR_BACKEND`, for PDFs and image files; OCR takes most of a conversion's time.

    One `DocumentConverter` for the whole run, so its models load once.
    """

    def __init__(self, *, threads: int | None = None) -> None:
        try:
            import onnxruntime  # noqa: F401  (RapidOCR's runtime; fail early, with the hint)
            from docling.datamodel.accelerator_options import AcceleratorOptions
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
            from docling.document_converter import (
                DocumentConverter,
                ImageFormatOption,
                PdfFormatOption,
            )
        except ImportError as error:
            raise ConverterUnavailableError(INSTALL_HINT) from error
        self.threads = threads or default_threads()
        options = PdfPipelineOptions(
            accelerator_options=AcceleratorOptions(num_threads=self.threads),
            ocr_options=RapidOcrOptions(backend=OCR_BACKEND),
        )
        self._converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=options),
                InputFormat.IMAGE: ImageFormatOption(pipeline_options=options),
            }
        )

    def to_markdown(self, source: Path) -> str:
        document = self._converter.convert(source).document
        return document.export_to_markdown(traverse_pictures=True)


def write_markdown(path: Path, text: str) -> None:
    """Write `text` as UTF-8 with a final newline, atomically (a failure keeps the old file).

    The file keeps the mode of the one it replaces, else gets the mode `open()` would give
    (0666 minus the umask), not `mkstemp`'s 0600.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = _existing_mode(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text if text.endswith("\n") else text + "\n")
        os.chmod(tmp, mode if mode is not None else 0o666 & ~_umask())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _existing_mode(path: Path) -> int | None:
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        return None


def _umask() -> int:
    """The process umask. Reading it means setting it: fine in this single-threaded CLI."""
    current = os.umask(0o022)
    os.umask(current)
    return current
