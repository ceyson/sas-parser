"""Core dataclasses shared across the scanner and extractors."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Statement:
    """A single (code-only) SAS statement with line tracking."""

    text: str
    line_start: int
    line_end: int


@dataclass
class Block:
    """A structural block: data step, proc block, proc sql, or macro def."""

    block_type: str  # data | proc | proc_sql | macro
    context_id: str
    line_start: int
    line_end: int
    header: str  # first statement / header text
    raw_text: str  # full raw text of the block
    proc_name: str | None = None  # for proc blocks
    macro_name: str | None = None  # for macro definitions
    statements: list[Statement] = field(default_factory=list)


@dataclass
class SasDocument:
    """A parsed SAS source file."""

    file_id: str
    path: Path
    input_root: Path
    raw_text: str
    lines: list[str]  # original physical lines (line-ending normalized)
    code_lines: list[str]  # per-line text with comments blanked out
    line_is_comment: list[bool]  # True if physical line is (entirely) a comment
    line_is_blank: list[bool]
    statements: list[Statement] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)

    @property
    def file_name(self) -> str:
        return self.path.name

    @property
    def relative_path(self) -> str:
        try:
            return str(self.path.relative_to(self.input_root))
        except ValueError:
            return str(self.path)

    @property
    def directory(self) -> str:
        return str(self.path.parent)

    @property
    def extension(self) -> str:
        return self.path.suffix.lstrip(".")


@dataclass
class MacroDef:
    name: str
    parameters_raw: str
    body_raw: str
    source_file: str
    line_start: int
    line_end: int


@dataclass
class ParseContext:
    """Shared mutable state built across all files (two-pass analysis)."""

    input_root: Path
    include_commented_code: bool = False
    # global name -> resolved value (best-effort)
    macro_vars: dict[str, str] = field(default_factory=dict)
    macro_defs: dict[str, MacroDef] = field(default_factory=dict)
    # libref -> normalized info (engine, persistence hint)
    librefs: dict[str, dict[str, Any]] = field(default_factory=dict)
    # filename fileref -> location type
    filerefs: dict[str, str] = field(default_factory=dict)
    documents: list[SasDocument] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)

    def add_warning(
        self,
        source_file: str,
        line_number: int | None,
        warning_type: str,
        message: str,
        raw_text: str = "",
        context_id: str = "",
    ) -> None:
        self.warnings.append(
            {
                "source_file": source_file,
                "line_number": line_number,
                "context_id": context_id,
                "warning_type": warning_type,
                "warning_message": message,
                "raw_text": raw_text,
            }
        )


@dataclass
class Record:
    """A generic output row tagged with its destination CSV name."""

    output: str  # e.g. "libnames"
    data: dict[str, Any]
