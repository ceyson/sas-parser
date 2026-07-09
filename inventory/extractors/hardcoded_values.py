"""constants.csv and code_lists.csv extractor."""
from __future__ import annotations

import re

from ..models import Block, ParseContext, Record, SasDocument
from ..utils import squash_ws
from .base import BaseExtractor

_IN_LIST = re.compile(r"([A-Za-z_]\w*)\s+(?:not\s+)?in\s*\(([^)]*)\)", re.IGNORECASE)
_COMPARE = re.compile(r"([A-Za-z_]\w*)\s*(>=|<=|>|<|=|ne|eq|gt|lt|ge|le)\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
_DATE_LIT = re.compile(r"""(['"])(\d{1,2}[A-Za-z]{3}\d{2,4})\1d?""", re.IGNORECASE)
_LOOKBACK = {"30", "60", "90", "180", "365", "12", "24", "36"}


class HardcodedValuesExtractor(BaseExtractor):
    name = "hardcoded_values"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            for stmt in block.statements:
                records.extend(self._code_lists(stmt, block, document))
                records.extend(self._constants(stmt, block, document))
        return records

    def _code_lists(self, stmt, block: Block, doc) -> list[Record]:
        out: list[Record] = []
        for m in _IN_LIST.finditer(stmt.text):
            field = m.group(1)
            values = m.group(2)
            items = [v.strip() for v in values.split(",") if v.strip()]
            usage = "filter" if re.search(r"\bwhere\b|\bif\b|\bhaving\b", stmt.text, re.IGNORECASE) else "feature"
            out.append(
                Record(
                    "code_lists",
                    {
                        "source_file": doc.relative_path,
                        "line_number": stmt.line_start,
                        "context_id": block.context_id,
                        "list_name_guess": f"{field}_list",
                        "field_name_guess": field,
                        "values_raw": values.strip(),
                        "value_count": len(items),
                        "used_in_feature_or_filter": usage,
                        "evidence_raw": squash_ws(stmt.text)[:200],
                    },
                )
            )
        return out

    def _constants(self, stmt, block: Block, doc) -> list[Record]:
        out: list[Record] = []
        text = stmt.text
        low = text.lower()
        first = low.split(None, 1)[0].rstrip(";") if low.split() else ""
        relevant = first in ("if", "where", "having") or "=" in text or "in (" in low
        used_in = "filter" if first in ("if", "where", "having") else "feature" if "=" in text else "unknown"

        # date literals
        for m in _DATE_LIT.finditer(text):
            out.append(self._const(doc, block, stmt, m.group(2), "date", text, used_in))
        # comparison thresholds
        for m in _COMPARE.finditer(text):
            num = m.group(3)
            ctype = "lookback_window" if num in _LOOKBACK and re.search(r"day|month|intck|intnx|window|lookback", low) else "threshold"
            out.append(self._const(doc, block, stmt, num, ctype, m.group(0), used_in))
        # quoted codes (short alnum codes) - only in code-list-like context
        if "in (" in low or "in(" in low:
            for m in re.finditer(r"""['"]([A-Za-z0-9]{1,10})['"]""", text):
                out.append(self._const(doc, block, stmt, m.group(1), "code", text, used_in))
        # paths
        for m in re.finditer(r"""['"]([^'"]*[/\\][^'"]*)['"]""", text):
            out.append(self._const(doc, block, stmt, m.group(1), "path", text, used_in))
        return out

    def _const(self, doc, block, stmt, raw, ctype, surrounding, used_in) -> Record:
        return Record(
            "constants",
            {
                "source_file": doc.relative_path,
                "line_number": stmt.line_start,
                "constant_raw": raw,
                "constant_type_guess": ctype,
                "surrounding_expression": squash_ws(surrounding)[:200],
                "used_in_context_id": block.context_id,
                "used_in_feature_or_filter_guess": used_in,
                "evidence_raw": squash_ws(stmt.text)[:200],
            },
        )
