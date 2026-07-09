"""Shared regex library, id/hash helpers, and redaction utilities."""
from __future__ import annotations

import hashlib
import re

# ---------------------------------------------------------------------------
# SAS macro keywords that must NOT be treated as user macro calls.
# ---------------------------------------------------------------------------
SAS_MACRO_KEYWORDS = {
    "let", "if", "then", "else", "do", "end", "mend", "macro", "put",
    "include", "global", "local", "return", "goto", "abort", "sysfunc",
    "sysevalf", "eval", "str", "nrstr", "quote", "nrquote", "bquote",
    "unquote", "scan", "substr", "upcase", "lowcase", "index", "length",
    "sysget", "symdel", "symexist", "to", "by", "while", "until", "window",
    "display", "input", "syscall", "list", "runmacro",
}

# ---------------------------------------------------------------------------
# Regex patterns (compiled, case-insensitive where relevant).
# ---------------------------------------------------------------------------
RE_INCLUDE = re.compile(r"%include\s+(.+?);", re.IGNORECASE | re.DOTALL)
RE_LIBNAME = re.compile(r"\blibname\s+(\w+)\b(.*?);", re.IGNORECASE | re.DOTALL)
RE_FILENAME = re.compile(r"\bfilename\s+(\w+)\b(.*?);", re.IGNORECASE | re.DOTALL)
RE_LET = re.compile(r"%let\s+([A-Za-z_]\w*)\s*=\s*(.*?);", re.IGNORECASE | re.DOTALL)
RE_MACRO_DEF = re.compile(r"%macro\s+([A-Za-z_]\w*)\s*(\((.*?)\))?\s*;", re.IGNORECASE | re.DOTALL)
RE_MEND = re.compile(r"%mend\b[^;]*;", re.IGNORECASE)
RE_MACRO_CALL = re.compile(r"%([A-Za-z_]\w*)\b\s*(\((.*?)\))?", re.IGNORECASE | re.DOTALL)
RE_MACRO_VAR_REF = re.compile(r"&([A-Za-z_]\w*)\.?")

# object identifier like libref.member or bare member; also quoted paths
RE_DATASET_TOKEN = re.compile(r"[A-Za-z_][\w]*\.[A-Za-z_][\w]*|[A-Za-z_][\w]*")
RE_QUOTED = re.compile(r"""(['"])(.*?)\1""", re.DOTALL)

RE_DATA_STMT = re.compile(r"\bdata\s+(.+?);", re.IGNORECASE | re.DOTALL)
RE_SET = re.compile(r"\bset\s+(.+?);", re.IGNORECASE | re.DOTALL)
RE_MERGE = re.compile(r"\bmerge\s+(.+?);", re.IGNORECASE | re.DOTALL)
RE_UPDATE = re.compile(r"\bupdate\s+(.+?);", re.IGNORECASE | re.DOTALL)
RE_MODIFY = re.compile(r"\bmodify\s+(.+?);", re.IGNORECASE | re.DOTALL)
RE_BY = re.compile(r"\bby\s+(.+?);", re.IGNORECASE)
RE_PROC = re.compile(r"\bproc\s+(\w+)\b(.*?);", re.IGNORECASE | re.DOTALL)

RE_ASSIGN = re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*(.+?);\s*$", re.IGNORECASE | re.DOTALL)
RE_IFTHEN = re.compile(
    r"\bif\s+(.+?)\s+then\s+(.+?)(?:;|$)", re.IGNORECASE | re.DOTALL
)

# dataset options ( ... ) trailing an object name
RE_DSOPT = re.compile(r"\(([^()]*)\)")

RE_NUMBER = re.compile(r"\b\d+(?:\.\d+)?\b")
RE_DATE_LITERAL = re.compile(r"""(['"])(\d{1,2}[A-Za-z]{3}\d{2,4})\1d""", re.IGNORECASE)
RE_IN_LIST = re.compile(r"\bin\s*\(([^)]*)\)", re.IGNORECASE)

REDACT_KEYS = re.compile(
    r"\b(pass(word)?|pwd|pw|uid|user(id|name)?|token|secret|apikey|api_key)\b\s*=\s*"
    r"""(?:(['"]).*?\4|[^\s;]+)""",
    re.IGNORECASE,
)

DATE_FUNCS = {"intnx", "intck", "today", "datepart", "mdy", "year", "month", "day", "date", "datetime", "yrdif"}
TEXT_FUNCS = {"substr", "scan", "compress", "upcase", "lowcase", "trim", "strip", "cats", "catx", "tranwrd", "index", "put", "input"}
AGG_FUNCS = {"sum", "mean", "count", "min", "max", "n", "avg", "median", "std"}


def make_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", errors="replace")).hexdigest()[:16]


def redact(text: str) -> str:
    """Redact obvious credentials from a raw statement."""
    def _sub(m: re.Match) -> str:
        return f"{m.group(1)}=<REDACTED>"

    return REDACT_KEYS.sub(_sub, text)


def squash_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


_id_counters: dict[str, int] = {}


def next_id(prefix: str) -> str:
    _id_counters[prefix] = _id_counters.get(prefix, 0) + 1
    return f"{prefix}_{_id_counters[prefix]:06d}"


def reset_ids() -> None:
    _id_counters.clear()


def resolve_macro_vars(raw: str, macro_vars: dict[str, str]) -> tuple[str, str]:
    """Best-effort substitution of &var. references.

    Returns (resolved_text, resolution_status) where status is one of
    fully_resolved | partially_resolved | unresolved | not_attempted.
    Never fabricates values; unresolved refs are left visible.
    """
    if raw is None:
        return "", "not_attempted"
    refs = RE_MACRO_VAR_REF.findall(raw)
    if not refs:
        return raw, "not_attempted"
    resolved_count = 0
    total = 0
    result = raw
    # iterate a few passes to handle nested refs like claims_&year.
    for _ in range(5):
        made_change = False

        def _sub(m: re.Match) -> str:
            nonlocal resolved_count, made_change
            name = m.group(1)
            if name.lower() in macro_vars:
                made_change = True
                return macro_vars[name.lower()]
            return m.group(0)

        new_result = RE_MACRO_VAR_REF.sub(_sub, result)
        if new_result == result:
            break
        result = new_result
        if not made_change:
            break
    remaining = RE_MACRO_VAR_REF.findall(result)
    total = len(set(r.lower() for r in refs))
    unresolved = len(set(r.lower() for r in remaining))
    resolved = total - unresolved
    if unresolved == 0:
        status = "fully_resolved"
    elif resolved > 0:
        status = "partially_resolved"
    else:
        status = "unresolved"
    return result, status
