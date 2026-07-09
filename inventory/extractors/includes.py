"""%include extractor -> includes.csv (+ pipeline clues via lineage pass)."""
from __future__ import annotations

import re
from pathlib import Path

from ..models import ParseContext, Record, SasDocument
from ..utils import RE_INCLUDE, resolve_macro_vars
from .base import BaseExtractor


class IncludesExtractor(BaseExtractor):
    name = "includes"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for stmt in document.statements:
            if "%include" not in stmt.text.lower():
                continue
            m = RE_INCLUDE.search(stmt.text)
            if not m:
                continue
            raw_arg = m.group(1).strip()
            # extract quoted path if present
            qm = re.search(r"""(['"])(.*?)\1""", raw_arg)
            path_raw = qm.group(2) if qm else raw_arg
            resolved, status = resolve_macro_vars(path_raw, context.macro_vars)

            resolution_status = _resolve_path(resolved, context.input_root, status)
            resolved_guess = resolution_status[1]
            status_final = resolution_status[0]

            records.append(
                Record(
                    "includes",
                    {
                        "source_file": document.relative_path,
                        "line_number": stmt.line_start,
                        "include_path_raw": path_raw,
                        "include_path_resolved_guess": resolved_guess,
                        "resolution_status": status_final,
                        "full_statement_raw": stmt.text,
                    },
                )
            )
        return records


def _resolve_path(path: str, root: Path, macro_status: str) -> tuple[str, str]:
    """Try to locate an included file by basename within the scanned root."""
    if "&" in path:
        return ("unresolved", path)
    base = Path(path).name
    matches = list(root.rglob(base)) if base else []
    if len(matches) == 1:
        return ("resolved", str(matches[0]))
    if len(matches) > 1:
        return ("ambiguous", str(matches[0]))
    return ("unresolved", path)
