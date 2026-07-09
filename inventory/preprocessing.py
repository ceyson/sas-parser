"""Comment handling and per-line classification.

Produces, per physical line:
- whether it is blank
- whether it is (entirely) a comment
- a "code" version with comment spans blanked out

Supports SAS comment styles:
- block comments: /* ... */  (can span lines)
- statement comments: * ... ;  (only when the statement starts with *)

The blanking keeps character offsets stable so downstream line numbers remain
accurate.
"""
from __future__ import annotations

import re


def _blank_block_comments(text: str) -> tuple[str, int]:
    """Replace /* ... */ spans with spaces (preserving newlines). Returns
    (new_text, count_of_comment_chars_removed_lines is handled elsewhere)."""
    out = []
    i = 0
    n = len(text)
    removed = 0
    in_string = None
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == in_string:
                in_string = None
            i += 1
            continue
        if ch in "'\"":
            in_string = ch
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            # consume until */
            j = text.find("*/", i + 2)
            if j == -1:
                j = n
                span = text[i:j]
            else:
                span = text[i:j + 2]
                j = j + 2
            # preserve newlines, blank everything else
            out.append("".join("\n" if c == "\n" else " " for c in span))
            removed += 1
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out), removed


def _blank_star_comments(line_code: str) -> str:
    """Blank a `* ... ;` statement-style comment on a single (code) line.

    Conservative: only treats it as a comment when the first non-space char is
    '*' (i.e. start of a statement). Ends at the first ';'.
    """
    stripped = line_code.lstrip()
    if not stripped.startswith("*"):
        return line_code
    # blank from the '*' to the terminating ';' if on same line
    idx = len(line_code) - len(stripped)
    semi = line_code.find(";", idx)
    if semi == -1:
        return line_code[:idx] + " " * (len(line_code) - idx)
    # blank through the terminating ';' inclusive so the line reads as a comment
    return line_code[:idx] + " " * (semi - idx + 1) + line_code[semi + 1:]


def preprocess(raw_text: str) -> tuple[list[str], list[str], list[bool], list[bool]]:
    """Return (physical_lines, code_lines, line_is_comment, line_is_blank)."""
    # normalize line endings
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    physical_lines = text.split("\n")

    blanked, _ = _blank_block_comments(text)
    code_lines_raw = blanked.split("\n")
    # ensure same length
    if len(code_lines_raw) != len(physical_lines):
        # pad defensively
        while len(code_lines_raw) < len(physical_lines):
            code_lines_raw.append("")
        code_lines_raw = code_lines_raw[: len(physical_lines)]

    code_lines: list[str] = []
    line_is_comment: list[bool] = []
    line_is_blank: list[bool] = []

    for phys, code in zip(physical_lines, code_lines_raw):
        code2 = _blank_star_comments(code)
        is_blank = phys.strip() == ""
        # comment line: original had content but code version is empty
        is_comment = (not is_blank) and code2.strip() == ""
        code_lines.append(code2)
        line_is_comment.append(is_comment)
        line_is_blank.append(is_blank)

    return physical_lines, code_lines, line_is_comment, line_is_blank
