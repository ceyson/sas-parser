"""field_usage extractor across data steps, proc sql, and procedures."""
from __future__ import annotations

import re

from ..models import Block, ParseContext, Record, SasDocument
from ..normalize import extract_field_names
from ..utils import squash_ws
from ._common import split_top_level
from .base import BaseExtractor

_FUNC_WORDS = {"sum", "mean", "count", "min", "max", "avg", "n", "std", "median"}


class FieldsExtractor(BaseExtractor):
    name = "fields"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            if block.block_type == "data":
                records.extend(self._data_step(block, document))
            elif block.block_type == "proc_sql":
                records.extend(self._proc_sql(block, document))
            elif block.block_type == "proc":
                records.extend(self._proc(block, document))
        return records

    def _row(self, doc, block, line, field, usage, expr, source="", alias="", conf="medium"):
        return Record(
            "field_usage",
            {
                "source_file": doc.relative_path,
                "line_number": line,
                "context_type": block.block_type,
                "context_id": block.context_id,
                "field_name": field,
                "source_object_guess": source,
                "table_alias_guess": alias,
                "usage_type": usage,
                "expression_raw": expr,
                "evidence_raw": squash_ws(expr)[:200],
                "confidence": conf,
            },
        )

    def _data_step(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            text = stmt.text
            low = text.lower()
            first = low.split(None, 1)[0].rstrip(";") if low.split() else ""
            am = re.match(r"^\s*([A-Za-z_]\w*)\s*=\s*(.+?);\s*$", text, re.DOTALL)
            if am and first not in ("if", "where", "keep", "drop", "rename", "by", "set", "merge", "label", "format", "do", "retain", "length"):
                out.append(self._row(doc, block, stmt.line_start, am.group(1), "assigned", squash_ws(text)))
                for f in extract_field_names(am.group(2)):
                    out.append(self._row(doc, block, stmt.line_start, f, "unknown", squash_ws(am.group(2)), conf="low"))
            elif first == "if":
                cond = re.sub(r"^\s*if\s+", "", text, flags=re.IGNORECASE)
                cond = re.split(r"\bthen\b", cond, flags=re.IGNORECASE)[0]
                for f in extract_field_names(cond):
                    out.append(self._row(doc, block, stmt.line_start, f, "filtered", squash_ws(cond)))
            elif first == "where":
                cond = re.sub(r"^\s*where\s+", "", text, flags=re.IGNORECASE).rstrip(";")
                for f in extract_field_names(cond):
                    out.append(self._row(doc, block, stmt.line_start, f, "filtered", squash_ws(cond)))
            elif first in ("keep", "drop"):
                usage = "kept" if first == "keep" else "dropped"
                args = re.sub(rf"^\s*{first}\s+", "", text, flags=re.IGNORECASE).rstrip(";")
                for f in re.findall(r"[A-Za-z_]\w*", args):
                    out.append(self._row(doc, block, stmt.line_start, f, usage, squash_ws(text)))
            elif first == "rename":
                args = re.sub(r"^\s*rename\s+", "", text, flags=re.IGNORECASE).rstrip(";")
                for old, new in re.findall(r"([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)", args):
                    out.append(self._row(doc, block, stmt.line_start, old, "renamed", f"{old}={new}"))
            elif first == "by":
                for f in re.findall(r"[A-Za-z_]\w*", self._args(text, "by")):
                    out.append(self._row(doc, block, stmt.line_start, f, "sorted", squash_ws(text)))
            elif first == "label":
                for f, _lbl in re.findall(r"([A-Za-z_]\w*)\s*=\s*(\"[^\"]*\"|'[^']*')", text):
                    out.append(self._row(doc, block, stmt.line_start, f, "labeled", squash_ws(text)))
            elif first == "format":
                for f in re.findall(r"[A-Za-z_]\w*", self._args(text, "format")):
                    out.append(self._row(doc, block, stmt.line_start, f, "formatted", squash_ws(text), conf="low"))
        return out

    def _proc_sql(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            text = stmt.text
            sm = re.search(r"\bselect\b(.*?)\bfrom\b", text, re.IGNORECASE | re.DOTALL)
            if sm:
                cols = split_top_level(sm.group(1), ",")
                for col in cols:
                    col = col.strip()
                    if col == "*":
                        out.append(self._row(doc, block, stmt.line_start, "*", "selected", "select *", conf="low"))
                        continue
                    am = re.search(r"\bas\s+([A-Za-z_]\w*)\s*$", col, re.IGNORECASE)
                    name = am.group(1) if am else col
                    alias = ""
                    src = ""
                    dm = re.match(r"^(\w+)\.(\w+)$", col)
                    if dm:
                        alias, name = dm.group(1), dm.group(2)
                    out.append(self._row(doc, block, stmt.line_start, name, "selected", squash_ws(col), alias=alias))
            for kw, usage in (("group\\s+by", "grouped"), ("order\\s+by", "sorted")):
                km = re.search(rf"\b{kw}\b(.*?)(?:\bhaving\b|\border\s+by\b|;|$)", text, re.IGNORECASE | re.DOTALL)
                if km:
                    for f in re.findall(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?", km.group(1)):
                        out.append(self._row(doc, block, stmt.line_start, f.split(".")[-1], usage, squash_ws(km.group(1))))
            wm = re.search(r"\bwhere\b(.*?)(?:\bgroup\s+by\b|\bhaving\b|\border\s+by\b|;|$)", text, re.IGNORECASE | re.DOTALL)
            if wm:
                for f in extract_field_names(wm.group(1)):
                    out.append(self._row(doc, block, stmt.line_start, f, "filtered", squash_ws(wm.group(1))))
            om = re.search(r"\bon\b(.*?)(?:\bwhere\b|;|$)", text, re.IGNORECASE | re.DOTALL)
            if om and "join" in text.lower():
                for f in re.findall(r"(\w+)\.(\w+)", om.group(1)):
                    out.append(self._row(doc, block, stmt.line_start, f[1], "joined", squash_ws(om.group(1)), alias=f[0]))
        return out

    def _proc(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            low = stmt.text.lower()
            first = low.split(None, 1)[0].rstrip(";") if low.split() else ""
            mapping = {
                "class": "class_variable", "var": "selected", "by": "grouped",
                "weight": "weight_variable", "freq": "freq_variable",
                "id": "selected", "ranks": "assigned",
            }
            if first in mapping:
                for f in re.findall(r"[A-Za-z_]\w*", self._args(stmt.text, first)):
                    out.append(self._row(doc, block, stmt.line_start, f, mapping[first], squash_ws(stmt.text)))
            elif first == "model":
                body = re.sub(r"^\s*model\s+", "", stmt.text, flags=re.IGNORECASE).rstrip(";")
                if "=" in body:
                    lhs, rhs = body.split("=", 1)
                    for f in re.findall(r"[A-Za-z_]\w*", re.sub(r"\(.*?\)", "", lhs)):
                        out.append(self._row(doc, block, stmt.line_start, f, "modeled_target", squash_ws(body)))
                    for f in re.findall(r"[A-Za-z_]\w*", re.split(r"/", rhs)[0]):
                        out.append(self._row(doc, block, stmt.line_start, f, "modeled_predictor", squash_ws(body)))
        return out

    @staticmethod
    def _args(text: str, kw: str) -> str:
        s = re.sub(rf"^\s*{kw}\s+", "", text, flags=re.IGNORECASE).rstrip(";")
        return re.split(r"/", s)[0]
