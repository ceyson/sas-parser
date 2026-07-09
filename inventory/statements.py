"""Semicolon-aware statement splitting over comment-blanked code lines.

Respects string literals so semicolons inside quotes do not split statements.
Tracks 1-indexed start/end line numbers.
"""
from __future__ import annotations

from .models import Statement


def split_statements(code_lines: list[str]) -> list[Statement]:
    """Split code (comment-blanked) into statements terminated by ';'."""
    statements: list[Statement] = []
    buf: list[str] = []
    buf_start_line: int | None = None
    in_string: str | None = None

    for lineno, line in enumerate(code_lines, start=1):
        i = 0
        n = len(line)
        while i < n:
            ch = line[i]
            if buf_start_line is None and not ch.isspace():
                buf_start_line = lineno
            if in_string:
                buf.append(ch)
                if ch == in_string:
                    in_string = None
                i += 1
                continue
            if ch in "'\"":
                in_string = ch
                buf.append(ch)
                i += 1
                continue
            if ch == ";":
                buf.append(";")
                text = "".join(buf).strip()
                if text:
                    statements.append(
                        Statement(
                            text=text,
                            line_start=buf_start_line or lineno,
                            line_end=lineno,
                        )
                    )
                buf = []
                buf_start_line = None
                i += 1
                continue
            buf.append(ch)
            i += 1
        buf.append("\n")

    # trailing unterminated buffer
    tail = "".join(buf).strip()
    if tail:
        statements.append(
            Statement(
                text=tail,
                line_start=buf_start_line or len(code_lines),
                line_end=len(code_lines),
            )
        )
    return statements
