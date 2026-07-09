"""Macro definitions and calls -> macros_defined.csv, macros_called.csv."""
from __future__ import annotations

import re

from ..models import ParseContext, Record, SasDocument
from ..utils import RE_MACRO_CALL, SAS_MACRO_KEYWORDS, make_hash, squash_ws
from .base import BaseExtractor


class MacrosExtractor(BaseExtractor):
    name = "macros"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        macro_ranges: list[tuple[int, int]] = []

        for block in document.blocks:
            if block.block_type != "macro":
                continue
            macro_ranges.append((block.line_start, block.line_end))
            body = block.raw_text
            records.append(
                Record(
                    "macros_defined",
                    {
                        "source_file": document.relative_path,
                        "line_start": block.line_start,
                        "line_end": block.line_end,
                        "macro_name": block.macro_name,
                        "parameters_raw": self._params(block.header),
                        "macro_body_hash": make_hash(body),
                        "macro_body_raw": body,
                        "purpose_guess": self._purpose(body),
                    },
                )
            )

        for stmt in document.statements:
            for m in RE_MACRO_CALL.finditer(stmt.text):
                name = m.group(1)
                if name.lower() in SAS_MACRO_KEYWORDS:
                    continue
                args = (m.group(3) or "").strip()
                call_raw = squash_ws(m.group(0))
                inside = any(lo <= stmt.line_start <= hi for lo, hi in macro_ranges)
                # exclude the %macro definition header itself
                if re.match(r"^\s*%macro\b", stmt.text, re.IGNORECASE) and stmt.line_start == m.start:
                    pass
                defn = context.macro_defs.get(name.lower())
                if defn:
                    status = "resolved"
                    def_file = defn.source_file
                else:
                    status = "unresolved"
                    def_file = ""
                records.append(
                    Record(
                        "macros_called",
                        {
                            "source_file": document.relative_path,
                            "line_number": stmt.line_start,
                            "macro_name": name,
                            "arguments_raw": args,
                            "call_raw": call_raw,
                            "inside_macro_definition": inside,
                            "resolved_definition_file_guess": def_file,
                            "resolution_status": status,
                        },
                    )
                )
        return records

    @staticmethod
    def _params(header: str) -> str:
        m = re.search(r"\((.*?)\)", header, re.DOTALL)
        return m.group(1).strip() if m else ""

    @staticmethod
    def _purpose(body: str) -> str:
        low = body.lower()
        if "proc export" in low or "outfile" in low:
            return "export"
        if "proc sql" in low or "create table" in low:
            return "query_or_extract"
        if re.search(r"\bthen\b.*=\s*1", low):
            return "flagging"
        if "proc means" in low or "proc summary" in low or "proc freq" in low:
            return "summarization"
        if "%put error" in low or "%abort" in low:
            return "validation"
        if "data " in low and "set " in low:
            return "data_preparation"
        return "unknown"
