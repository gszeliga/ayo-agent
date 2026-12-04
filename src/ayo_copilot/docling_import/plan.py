"""What a run does with each file: scan a file or a folder, name the Markdown, skip the done.

Pure file-system logic, no docling: `plan_import` returns a `Plan` (one `Item` per document,
and the scanned files it leaves out, each with a reason), or raises `PlanError` before
anything is written (unsupported file given by name, missing path, two sources that would
write the same Markdown file).
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

# Formats docling converts (its `InputFormat`s that make sense for documents).
CONVERTIBLE_SUFFIXES = frozenset(
    {
        ".pdf",
        ".docx",
        ".pptx",
        ".xlsx",
        ".html",
        ".htm",
        ".csv",
        ".adoc",
        ".asciidoc",
        ".png",
        ".jpg",
        ".jpeg",
        ".tif",
        ".tiff",
        ".bmp",
        ".webp",
    }
)
# Old binary Office formats docling cannot read: converted to the newer one first (office.py).
LEGACY_SUFFIXES = {".ppt": ".pptx", ".doc": ".docx", ".xls": ".xlsx"}
MARKDOWN_SUFFIX = ".md"


class Action(StrEnum):
    CONVERT = "convert"  # convert the source, write the Markdown
    UP_TO_DATE = "up_to_date"  # the Markdown is newer than its source: leave it
    AS_IS = "as_is"  # the source already is Markdown


@dataclass(frozen=True)
class Item:
    """One document of the run: its source, the Markdown it ends up as, and what to do."""

    source: Path
    markdown: Path
    action: Action


OFFICE_HINT = "an old Office format: install OnlyOffice or LibreOffice, or pass --office-converter"


class SkipReason(StrEnum):
    UNSUPPORTED = "unsupported"  # a type no step reads
    NO_OFFICE_CONVERTER = "no_office_converter"  # an old Office file, and no converter here
    NEWER_FORMAT = "newer_format"  # an old Office file next to its newer-format copy


@dataclass(frozen=True)
class Skipped:
    """A scanned file the run leaves out, and why."""

    path: Path
    reason: SkipReason


@dataclass(frozen=True)
class Plan:
    """A run's documents, sorted by source, and the scanned files it leaves out."""

    items: list[Item]
    skipped: list[Skipped] = field(default_factory=list)


class PlanError(Exception):
    """The run cannot start; the message names the files, never their content."""


def plan_import(
    path: Path,
    *,
    out_dir: Path | None = None,
    recursive: bool = False,
    reconvert: bool = False,
    legacy: bool = False,
    exclude: Sequence[Path] = (),
) -> Plan:
    """The plan for `path` (a file or a folder): items and skipped files, sorted by path.

    The Markdown goes next to its source, or under `out_dir`, keeping the source's folder
    relative to the scanned one. A Markdown file that is the output of a scanned source is
    that source's output, not a document of its own. Old Office files (`LEGACY_SUFFIXES`)
    are sources only when `legacy` (an office converter is available), and never when their
    newer-format copy sits next to them. A scanned file of any other type is skipped
    (hidden files and folders are not scanned at all, nor `out_dir` and the `exclude`
    folders: another stage's input, such as `--cards`).
    """
    if not path.exists():
        raise PlanError(f"no such file or folder: {path}")
    if path.is_file():
        root = path.parent
        suffix = path.suffix.lower()
        if suffix in LEGACY_SUFFIXES and not legacy:
            raise PlanError(f"{path}: {OFFICE_HINT}")
        if suffix not in CONVERTIBLE_SUFFIXES | LEGACY_SUFFIXES.keys() | {MARKDOWN_SUFFIX}:
            raise PlanError(f"unsupported file type: {path}")
        files = [path]
    else:
        root = path
        files = _scan(path, recursive=recursive, skip=[*exclude, *([out_dir] if out_dir else [])])

    skipped: list[Skipped] = []
    sources = []
    present = {(f.parent, f.stem, f.suffix.lower()) for f in files}
    for f in files:
        suffix = f.suffix.lower()
        if suffix in CONVERTIBLE_SUFFIXES:
            sources.append(f)
        elif suffix in LEGACY_SUFFIXES:
            if (f.parent, f.stem, LEGACY_SUFFIXES[suffix]) in present:
                skipped.append(Skipped(f, SkipReason.NEWER_FORMAT))
            elif legacy:
                sources.append(f)
            else:
                skipped.append(Skipped(f, SkipReason.NO_OFFICE_CONVERTER))
        elif suffix != MARKDOWN_SUFFIX:
            skipped.append(Skipped(f, SkipReason.UNSUPPORTED))

    targets: dict[Path, list[Path]] = {}
    for source in sources:
        targets.setdefault(_markdown_for(source, root, out_dir), []).append(source)
    clashes = {target: group for target, group in targets.items() if len(group) > 1}
    if clashes:
        lines = [
            f"  {target}: " + ", ".join(str(s) for s in group)
            for target, group in sorted(clashes.items())
        ]
        raise PlanError("these files would write the same Markdown file:\n" + "\n".join(lines))

    outputs = {target.resolve() for target in targets}
    items = [
        Item(source, target, _action(source, target, reconvert))
        for target, (source,) in targets.items()
    ]
    items += [
        Item(f, f, Action.AS_IS)
        for f in files
        if f.suffix.lower() == MARKDOWN_SUFFIX and f.resolve() not in outputs
    ]
    return Plan(sorted(items, key=lambda item: item.source), sorted(skipped, key=lambda s: s.path))


def _scan(folder: Path, *, recursive: bool, skip: Sequence[Path]) -> list[Path]:
    """Regular files under `folder`, without hidden ones and without the `skip` trees."""
    skipped = [path.resolve() for path in skip]
    found = []
    for entry in folder.rglob("*") if recursive else folder.iterdir():
        relative = entry.relative_to(folder)
        if any(part.startswith(".") for part in relative.parts) or not entry.is_file():
            continue
        if any(entry.resolve().is_relative_to(tree) for tree in skipped):
            continue
        found.append(entry)
    return found


def _markdown_for(source: Path, root: Path, out_dir: Path | None) -> Path:
    name = source.stem + MARKDOWN_SUFFIX
    if out_dir is None:
        return source.with_name(name)
    return out_dir / source.parent.relative_to(root) / name


def _action(source: Path, markdown: Path, reconvert: bool) -> Action:
    if not reconvert and markdown.is_file() and markdown.stat().st_mtime >= source.stat().st_mtime:
        return Action.UP_TO_DATE
    return Action.CONVERT
