"""filters.csv and population_rules.csv extractor."""
from __future__ import annotations

import re

from ..models import Block, ParseContext, Record, SasDocument
from ..normalize import extract_field_names
from ..utils import squash_ws
from ._common import parse_dataset_options, split_objects
from .base import BaseExtractor


class FiltersExtractor(BaseExtractor):
    name = "filters"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            ctx_type = block.block_type
            for stmt in block.statements:
                records.extend(self._stmt_filters(stmt, block, document, ctx_type))
        return records

    def _stmt_filters(self, stmt, block: Block, doc, ctx_type) -> list[Record]:
        out: list[Record] = []
        text = stmt.text
        low = text.lower()
        first = low.split(None, 1)[0].rstrip(";") if low.split() else ""

        filters: list[tuple[str, str, str]] = []  # (filter_type, expr, incl_excl)

        if first == "where":
            expr = re.sub(r"^\s*where\s+", "", text, flags=re.IGNORECASE).rstrip(";")
            filters.append(("where", expr, "inclusion"))
        elif first == "if":
            body = re.sub(r"^\s*if\s+", "", text, flags=re.IGNORECASE).rstrip(";")
            if re.search(r"\bthen\s+delete\b", low):
                filters.append(("if", re.split(r"\bthen\b", body, flags=re.IGNORECASE)[0], "exclusion"))
            elif "then" not in low:
                # subsetting if
                filters.append(("if", body, "inclusion"))
        elif first == "delete":
            filters.append(("delete", squash_ws(text), "exclusion"))
        elif first == "having":
            expr = re.sub(r"^\s*having\s+", "", text, flags=re.IGNORECASE).rstrip(";")
            filters.append(("having", expr, "unknown"))

        # SQL where / on inside statement
        if ctx_type == "proc_sql":
            wm = re.search(r"\bwhere\b(.*?)(?:\bgroup\s+by\b|\bhaving\b|\border\s+by\b|;|$)",
                           text, re.IGNORECASE | re.DOTALL)
            if wm and first != "where":
                filters.append(("where", squash_ws(wm.group(1)), "inclusion"))
            hm = re.search(r"\bhaving\b(.*?)(?:\border\s+by\b|;|$)", text, re.IGNORECASE | re.DOTALL)
            if hm:
                filters.append(("having", squash_ws(hm.group(1)), "unknown"))
            om = re.search(r"\bon\b(.*?)(?:\bwhere\b|\bgroup\b|;|$)", text, re.IGNORECASE | re.DOTALL)
            if om and "join" in low:
                filters.append(("sql_on_condition", squash_ws(om.group(1)), "unknown"))

        # dataset option where=
        for _name, opts in split_objects(re.sub(r"^\s*(set|merge|data|update|modify)\s+", "", text, flags=re.IGNORECASE).rstrip(";")) if first in ("set", "merge", "update", "modify") else []:
            om = parse_dataset_options(opts)
            if "where" in om:
                filters.append(("dataset_option_where", om["where"], "inclusion"))

        for ftype, expr, incl in filters:
            fields = extract_field_names(expr)
            out.append(
                Record(
                    "filters",
                    {
                        "source_file": doc.relative_path,
                        "line_number": stmt.line_start,
                        "context_type": ctx_type,
                        "context_id": block.context_id,
                        "filter_type": ftype,
                        "filter_expression_raw": squash_ws(expr),
                        "fields_used_guess": ";".join(fields),
                        "constants_used": ";".join(_consts(expr)),
                        "date_window_guess": _date_window(expr),
                        "inclusion_exclusion_guess": incl,
                        "evidence_raw": squash_ws(text)[:200],
                    },
                )
            )
            # population rule heuristic
            rule_type = _rule_type(expr, ftype)
            if rule_type:
                out.append(
                    Record(
                        "population_rules",
                        {
                            "source_file": doc.relative_path,
                            "line_number": stmt.line_start,
                            "context_id": block.context_id,
                            "rule_expression_raw": squash_ws(expr),
                            "fields_used_guess": ";".join(fields),
                            "constants_used": ";".join(_consts(expr)),
                            "date_window_guess": _date_window(expr),
                            "rule_type_guess": rule_type,
                            "evidence_raw": squash_ws(text)[:200],
                            "confidence": "medium",
                        },
                    )
                )
        return out


def _consts(expr: str) -> list[str]:
    nums = re.findall(r"(?<![A-Za-z_&])\d+(?:\.\d+)?", expr)
    quoted = re.findall(r"""['"]([^'"]*)['"]""", expr)
    return list(nums) + quoted


def _date_window(expr: str) -> str:
    m = re.search(r"intnx\s*\([^,]*,[^,]*,\s*(-?\d+)", expr, re.IGNORECASE)
    if m:
        return m.group(1)
    m2 = re.search(r"(\d+)\s*(day|days|month|months|year|years)\b", expr, re.IGNORECASE)
    if m2:
        return f"{m2.group(1)} {m2.group(2)}"
    return ""


def _rule_type(expr: str, ftype: str) -> str | None:
    low = expr.lower()
    if "intnx" in low or "intck" in low or re.search(r"date\b|_dt\b", low):
        return "date_window"
    if ftype in ("delete",) or "delete" in low:
        return "exclusion"
    if re.search(r"\bage\b|\benroll|\beligib", low):
        return "eligibility"
    if re.search(r"\bne\b|\bnot in\b|!=|<>", low):
        return "exclusion"
    if re.search(r"\bin\s*\(|>=|<=|>|<", low):
        return "eligibility"
    return None
