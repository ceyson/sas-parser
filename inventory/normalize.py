"""Conservative normalization for object names, expressions, and signatures."""
from __future__ import annotations

import re

from .utils import AGG_FUNCS, DATE_FUNCS

_WORK_PREFIXES = {"work"}


def normalize_object_name(raw: str) -> str:
    """Lowercase libref.member; strip dataset options and aliases.

    Preserves quoted physical paths (external files) as-is except surrounding
    whitespace.
    """
    if raw is None:
        return ""
    name = raw.strip()
    # strip trailing dataset options ( ... )
    name = re.sub(r"\(.*\)\s*$", "", name, flags=re.DOTALL).strip()
    # quoted physical path -> keep inner path
    m = re.match(r"""^(['"])(.*)\1$""", name, flags=re.DOTALL)
    if m:
        return m.group(2).strip()
    # drop trailing dataset alias "as x" or bare alias
    name = re.sub(r"\s+as\s+\w+$", "", name, flags=re.IGNORECASE)
    return name.lower()


def split_libref_member(normalized: str) -> tuple[str | None, str | None]:
    """Return (libref, member) if it looks like a two-level name."""
    if not normalized:
        return None, None
    # a physical path is not a two-level dataset name
    if "/" in normalized or "\\" in normalized:
        return None, None
    parts = normalized.split(".")
    if len(parts) == 2 and all(re.match(r"^[A-Za-z_]\w*$", p) for p in parts):
        return parts[0], parts[1]
    return None, normalized if re.match(r"^[A-Za-z_]\w*$", normalized) else None


def persistence_guess(normalized: str, librefs: dict) -> str:
    lib, member = split_libref_member(normalized)
    if "/" in normalized or "\\" in normalized:
        return "external_file"
    if lib is None:
        return "unknown"
    if lib in _WORK_PREFIXES:
        return "work_temp"
    info = librefs.get(lib, {})
    if info.get("is_database"):
        return "external_database"
    if info.get("is_external"):
        return "permanent_sas_library"
    return "permanent_sas_library"


def external_internal_guess(normalized: str, librefs: dict) -> str:
    lib, _ = split_libref_member(normalized)
    if "/" in normalized or "\\" in normalized:
        return "external_input"
    if lib is None:
        return "unknown"
    info = librefs.get(lib, {})
    if info.get("is_database"):
        return "external_input"
    if lib in _WORK_PREFIXES:
        return "internal_intermediate"
    return "unknown"


def object_type_guess(normalized: str, librefs: dict) -> str:
    if "/" in normalized or "\\" in normalized:
        low = normalized.lower()
        if low.endswith((".xlsx", ".xls", ".csv", ".txt", ".dat", ".pdf", ".rtf")):
            return "file"
        return "file"
    lib, _ = split_libref_member(normalized)
    if lib and librefs.get(lib, {}).get("is_database"):
        return "database_table"
    if lib:
        return "sas_dataset"
    if "&" in normalized:
        return "macro_resolved_unknown"
    return "unknown"


def normalize_expression(expr: str) -> str:
    """Lowercase function names, squash whitespace, preserve string literals."""
    if expr is None:
        return ""
    literals: list[str] = []

    def _stash(m: re.Match) -> str:
        literals.append(m.group(0))
        return f"\x00{len(literals) - 1}\x00"

    tmp = re.sub(r"""(['"]).*?\1""", _stash, expr, flags=re.DOTALL)
    tmp = re.sub(r"\s+", " ", tmp).strip()
    # lowercase identifiers/functions outside literals
    tmp = tmp.lower()
    for i, lit in enumerate(literals):
        tmp = tmp.replace(f"\x00{i}\x00", lit)
    return tmp


def semantic_signature(expr: str) -> str:
    """Build a coarse signature: constants -> placeholders, funcs preserved.

    Intentionally conservative; used only to *suggest* equivalence candidates.
    """
    norm = normalize_expression(expr)
    # replace quoted literals with STR
    sig = re.sub(r"""(['"]).*?\1""", "STR", norm, flags=re.DOTALL)
    # replace numeric constants with NUM
    sig = re.sub(r"\b\d+(?:\.\d+)?\b", "NUM", sig)
    sig = re.sub(r"\s+", " ", sig).strip()
    return sig


def extract_field_names(expr: str) -> list[str]:
    """Pull candidate field identifiers from an expression (best-effort)."""
    if not expr:
        return []
    # remove string literals
    tmp = re.sub(r"""(['"]).*?\1""", " ", expr, flags=re.DOTALL)
    tokens = re.findall(r"[A-Za-z_]\w*", tmp)
    funcs = DATE_FUNCS | AGG_FUNCS | {
        "then", "else", "if", "and", "or", "not", "in", "eq", "ne", "gt",
        "lt", "ge", "le", "today", "put", "input",
    }
    out: list[str] = []
    for t in tokens:
        if t.lower() in funcs:
            continue
        if t.lower() in {"substr", "scan", "compress", "upcase", "lowcase", "coalesce", "trim", "strip"}:
            continue
        if t not in out:
            out.append(t)
    return out
