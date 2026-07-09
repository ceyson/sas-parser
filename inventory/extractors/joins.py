"""joins.csv extractor: SQL joins and DATA step merges."""
from __future__ import annotations

import re

from ..models import Block, ParseContext, Record, SasDocument
from ..normalize import normalize_object_name
from ..utils import squash_ws
from ._common import parse_dataset_options, split_objects
from .base import BaseExtractor

_JOIN_KW = re.compile(
    r"\b(inner\s+join|left\s+(?:outer\s+)?join|right\s+(?:outer\s+)?join|"
    r"full\s+(?:outer\s+)?join|cross\s+join|join)\b",
    re.IGNORECASE,
)
_JOIN_TYPE = {
    "join": "inner_join", "inner join": "inner_join",
    "left join": "left_join", "left outer join": "left_join",
    "right join": "right_join", "right outer join": "right_join",
    "full join": "full_join", "full outer join": "full_join",
    "cross join": "cross_join",
}


class JoinsExtractor(BaseExtractor):
    name = "joins"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            if block.block_type == "proc_sql":
                records.extend(self._sql(block, document))
            elif block.block_type == "data":
                records.extend(self._merge(block, document))
        return records

    def _sql(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            fm = re.search(
                r"\bfrom\b(.*?)(?:\bwhere\b|\bgroup\s+by\b|\bhaving\b|\border\s+by\b|;|$)",
                stmt.text, re.IGNORECASE | re.DOTALL,
            )
            if not fm:
                continue
            clause = fm.group(1)
            # comma cross joins
            if "," in clause and not _JOIN_KW.search(clause):
                objs = [self._obj_alias(p) for p in clause.split(",") if p.strip()]
                if len(objs) >= 2:
                    out.append(self._sql_row(doc, block, stmt, "cross_join",
                                             objs[0], objs[1], "", True))
                continue
            parts = _JOIN_KW.split(clause)
            kinds = _JOIN_KW.findall(clause)
            if not kinds:
                continue
            base = self._obj_alias(parts[0])
            for i, kw in enumerate(kinds):
                right_seg = parts[i + 1]
                on_m = re.search(r"\bon\b(.*)", right_seg, re.IGNORECASE | re.DOTALL)
                on_cond = squash_ws(on_m.group(1)) if on_m else ""
                right_part = re.split(r"\bon\b", right_seg, flags=re.IGNORECASE)[0]
                right = self._obj_alias(right_part)
                jtype = _JOIN_TYPE.get(kw.lower().strip(), "unknown")
                m2m = jtype == "cross_join" or not on_cond
                out.append(self._sql_row(doc, block, stmt, jtype, base, right, on_cond, m2m))
        return out

    def _sql_row(self, doc, block, stmt, jtype, left, right, on_cond, m2m):
        return Record(
            "joins",
            {
                "source_file": doc.relative_path,
                "line_number": stmt.line_start,
                "context_type": "proc_sql",
                "context_id": block.context_id,
                "join_type_guess": jtype,
                "left_or_base_object_raw": left[0],
                "right_object_raw": right[0],
                "left_alias": left[1],
                "right_alias": right[1],
                "join_condition_raw": on_cond,
                "by_variables": "",
                "in_flags_raw": "",
                "many_to_many_risk_guess": bool(m2m),
                "sort_dependency_guess": False,
                "evidence_raw": squash_ws(stmt.text)[:200],
            },
        )

    @staticmethod
    def _obj_alias(piece: str):
        p = piece.strip().rstrip(",")
        m = re.match(r"^([A-Za-z_][\w.&]*)\s+(?:as\s+)?(\w+)", p, re.IGNORECASE)
        if m:
            return (m.group(1), m.group(2))
        m2 = re.match(r"^([A-Za-z_][\w.&]*)", p)
        return (m2.group(1) if m2 else p, "")

    def _merge(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        merge_stmt = by_vars = ""
        objs: list[tuple[str, str]] = []
        in_flags: list[str] = []
        line = block.line_start
        has_subset_if = False
        for stmt in block.statements:
            low = stmt.text.lower()
            first = low.split(None, 1)[0].rstrip(";") if low.split() else ""
            if first == "merge":
                arg = re.sub(r"^\s*merge\s+", "", stmt.text, flags=re.IGNORECASE).rstrip(";")
                line = stmt.line_start
                for name, opts in split_objects(arg):
                    objs.append((name, opts))
                    om = parse_dataset_options(opts)
                    if "in" in om:
                        in_flags.append(f"{name}:{om['in']}")
            elif first == "by":
                by_vars = squash_ws(re.sub(r"^\s*by\s+", "", stmt.text, flags=re.IGNORECASE).rstrip(";"))
            elif re.match(r"^\s*if\s+\w+\s*;", stmt.text, re.IGNORECASE):
                has_subset_if = True
        if len(objs) >= 2:
            out.append(
                Record(
                    "joins",
                    {
                        "source_file": doc.relative_path,
                        "line_number": line,
                        "context_type": "data_step",
                        "context_id": block.context_id,
                        "join_type_guess": "data_step_merge",
                        "left_or_base_object_raw": objs[0][0],
                        "right_object_raw": objs[1][0],
                        "left_alias": "",
                        "right_alias": "",
                        "join_condition_raw": by_vars,
                        "by_variables": by_vars,
                        "in_flags_raw": ";".join(in_flags),
                        "many_to_many_risk_guess": not bool(by_vars),
                        "sort_dependency_guess": True,
                        "evidence_raw": f"merge {'; '.join(o[0] for o in objs)} by {by_vars}",
                    },
                )
            )
        return out
