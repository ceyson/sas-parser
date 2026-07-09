"""Detect structural blocks (data step, proc, proc sql, macro def).

Blocks are the primary unit of context for most extractors. Boundaries are
detected conservatively; unterminated blocks emit a parse warning and are
bounded at the next opener or end-of-file.
"""
from __future__ import annotations

import re

from .models import Block, ParseContext, SasDocument, Statement
from .utils import next_id

_DATA_RE = re.compile(r"^\s*data\b", re.IGNORECASE)
_PROC_RE = re.compile(r"^\s*proc\s+(\w+)", re.IGNORECASE)
_PROC_SQL_RE = re.compile(r"^\s*proc\s+sql\b", re.IGNORECASE)
_RUN_RE = re.compile(r"^\s*run\s*;", re.IGNORECASE)
_QUIT_RE = re.compile(r"^\s*quit\s*;", re.IGNORECASE)
_MACRO_RE = re.compile(r"^\s*%macro\s+(\w+)", re.IGNORECASE)
_MEND_RE = re.compile(r"^\s*%mend\b", re.IGNORECASE)


def build_blocks(doc: SasDocument, ctx: ParseContext) -> None:
    """Populate doc.blocks with detected step and macro blocks."""
    statements = doc.statements
    blocks: list[Block] = []

    current: Block | None = None
    open_kind: str | None = None  # data | proc | proc_sql | macro
    macro_depth = 0

    def close_current(end_line: int) -> None:
        nonlocal current, open_kind
        if current is not None:
            current.line_end = end_line
            current.raw_text = _slice_raw(doc, current.line_start, current.line_end)
            blocks.append(current)
        current = None
        open_kind = None

    for stmt in statements:
        text = stmt.text
        m_macro = _MACRO_RE.match(text)
        m_mend = _MEND_RE.match(text)
        m_sql = _PROC_SQL_RE.match(text)
        m_proc = _PROC_RE.match(text)
        m_data = _DATA_RE.match(text)
        m_run = _RUN_RE.match(text)
        m_quit = _QUIT_RE.match(text)

        # Macro definition handling (can wrap steps)
        if m_macro:
            name = m_macro.group(1)
            params = ""
            pm = re.search(r"\((.*?)\)", text, re.DOTALL)
            if pm:
                params = pm.group(1).strip()
            mblock = Block(
                block_type="macro",
                context_id=next_id("macro"),
                line_start=stmt.line_start,
                line_end=stmt.line_end,
                header=text,
                raw_text="",
                macro_name=name,
            )
            mblock.statements.append(stmt)
            blocks.append(mblock)  # provisional; end fixed at %mend
            _open_macros.append(mblock)
            macro_depth += 1
            continue
        if m_mend:
            if _open_macros:
                mb = _open_macros.pop()
                mb.line_end = stmt.line_end
                mb.raw_text = _slice_raw(doc, mb.line_start, mb.line_end)
                macro_depth = max(0, macro_depth - 1)
            continue

        # Step openers close any prior unterminated step
        if m_sql:
            if current is not None:
                _warn_unterminated(ctx, doc, current)
                close_current(stmt.line_start - 1)
            current = Block(
                block_type="proc_sql",
                context_id=next_id("procsql"),
                line_start=stmt.line_start,
                line_end=stmt.line_end,
                header=text,
                raw_text="",
                proc_name="sql",
            )
            open_kind = "proc_sql"
            current.statements.append(stmt)
            continue
        if m_proc:
            if current is not None:
                _warn_unterminated(ctx, doc, current)
                close_current(stmt.line_start - 1)
            current = Block(
                block_type="proc",
                context_id=next_id("proc"),
                line_start=stmt.line_start,
                line_end=stmt.line_end,
                header=text,
                raw_text="",
                proc_name=m_proc.group(1).lower(),
            )
            open_kind = "proc"
            current.statements.append(stmt)
            continue
        if m_data:
            if current is not None:
                _warn_unterminated(ctx, doc, current)
                close_current(stmt.line_start - 1)
            current = Block(
                block_type="data",
                context_id=next_id("datastep"),
                line_start=stmt.line_start,
                line_end=stmt.line_end,
                header=text,
                raw_text="",
            )
            open_kind = "data"
            current.statements.append(stmt)
            continue

        if current is not None:
            current.statements.append(stmt)
            if m_run or m_quit:
                close_current(stmt.line_end)
            continue
        # statement outside any block (e.g. options, %let, libname) - ignored here

    if current is not None:
        _warn_unterminated(ctx, doc, current)
        close_current(statements[-1].line_end if statements else current.line_start)

    for mb in _open_macros:
        ctx.add_warning(
            doc.relative_path, mb.line_start, "unterminated_macro",
            f"%macro {mb.macro_name} has no matching %mend", mb.header,
            mb.context_id,
        )
        mb.line_end = statements[-1].line_end if statements else mb.line_start
        mb.raw_text = _slice_raw(doc, mb.line_start, mb.line_end)
    _open_macros.clear()

    doc.blocks = blocks


_open_macros: list[Block] = []


def _slice_raw(doc: SasDocument, line_start: int, line_end: int) -> str:
    lines = doc.lines[line_start - 1: line_end]
    return "\n".join(lines)


def _warn_unterminated(ctx: ParseContext, doc: SasDocument, block: Block) -> None:
    ctx.add_warning(
        doc.relative_path,
        block.line_start,
        "unterminated_block",
        f"{block.block_type} block appears to lack a run;/quit; terminator",
        block.header,
        block.context_id,
    )
