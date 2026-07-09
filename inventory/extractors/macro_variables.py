"""%let macro variable extractor -> macro_variables.csv."""
from __future__ import annotations

import re

from ..models import ParseContext, Record, SasDocument
from ..utils import RE_LET, resolve_macro_vars, squash_ws
from .base import BaseExtractor


class MacroVariablesExtractor(BaseExtractor):
    name = "macro_variables"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for stmt in document.statements:
            if not re.match(r"^\s*%let\b", stmt.text, re.IGNORECASE):
                continue
            m = RE_LET.search(stmt.text)
            if not m:
                continue
            name = m.group(1)
            value = m.group(2).strip()
            normalized, _status = resolve_macro_vars(value, context.macro_vars)
            records.append(
                Record(
                    "macro_variables",
                    {
                        "source_file": document.relative_path,
                        "line_number": stmt.line_start,
                        "macro_variable_name": name,
                        "assigned_value_raw": value,
                        "assigned_value_normalized_guess": normalized,
                        "value_type_guess": self._guess_type(name, value, context),
                        "full_statement_raw": squash_ws(stmt.text),
                    },
                )
            )
        return records

    @staticmethod
    def _guess_type(name: str, value: str, context: ParseContext) -> str:
        v = value.strip()
        low = v.lower()
        nlow = name.lower()
        if re.search(r"\d{1,2}[A-Za-z]{3}\d{2,4}", v):
            return "date"
        if "/" in v or "\\" in v:
            return "path"
        if "," in v and re.search(r"""['"]""", v):
            return "code_list"
        if re.fullmatch(r"-?\d+(?:\.\d+)?", v):
            if "date" in nlow or re.fullmatch(r"\d{8}", v):
                return "date" if "date" in nlow else "number"
            return "number"
        if re.fullmatch(r"[A-Za-z_]\w*\.[A-Za-z_][\w.&]*", v):
            return "dataset"
        if v.lower() in context.librefs:
            return "libref"
        if re.match(r"""^['"].*['"]$""", v):
            return "string"
        if "&" in v:
            return "unknown"
        if re.fullmatch(r"[A-Za-z_]\w*", v):
            return "libref" if low in context.librefs else "string"
        return "unknown"
