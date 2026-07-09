"""PROC SQL extractor: input/output tables + table aliases."""
from __future__ import annotations

import re

from ..models import Block, ParseContext, Record, SasDocument
from ..normalize import normalize_object_name, split_libref_member
from ..utils import resolve_macro_vars, squash_ws
from .base import BaseExtractor

_CREATE_RE = re.compile(
    r"\bcreate\s+(table|view)\s+([A-Za-z_][\w.&]*)\s*(?:\((.*?)\))?\s+as\b",
    re.IGNORECASE | re.DOTALL,
)
_FROM_RE = re.compile(
    r"\bfrom\b(.*?)(?:\bwhere\b|\bgroup\s+by\b|\bhaving\b|\border\s+by\b|;|$)",
    re.IGNORECASE | re.DOTALL,
)
_JOIN_SPLIT = re.compile(
    r"\b(?:inner\s+join|left\s+join|right\s+join|full\s+join|left\s+outer\s+join|"
    r"right\s+outer\s+join|full\s+outer\s+join|cross\s+join|join)\b",
    re.IGNORECASE,
)


class ProcSqlExtractor(BaseExtractor):
    name = "proc_sql"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            if block.block_type != "proc_sql":
                continue
            for stmt in block.statements:
                records.extend(self._handle_stmt(stmt, block, document, context))
        return records

    def _handle_stmt(self, stmt, block: Block, doc: SasDocument, ctx: ParseContext):
        records: list[Record] = []
        text = stmt.text
        low = text.lower()
        if "select" not in low and "create" not in low:
            return records

        # ---- create table/view -> output ----
        cm = _CREATE_RE.search(text)
        if cm:
            obj = cm.group(2)
            opts = cm.group(3) or ""
            resolved, status = resolve_macro_vars(obj, ctx.macro_vars)
            norm = normalize_object_name(resolved)
            lib, member = split_libref_member(norm)
            records.append(
                Record(
                    "output_tables",
                    {
                        "source_file": doc.relative_path,
                        "line_number": stmt.line_start,
                        "context_type": "proc_sql",
                        "context_id": block.context_id,
                        "output_object_raw": obj,
                        "output_object_normalized": norm,
                        "libref": lib or "",
                        "member_name": member or "",
                        "output_method": "proc_sql_create_table",
                        "overwrite_or_append_guess": "overwrite",
                        "dataset_options_raw": opts,
                        "resolution_status": status,
                        "evidence_raw": squash_ws(text[:200]),
                    },
                )
            )

        # ---- from clause -> inputs + aliases ----
        fm = _FROM_RE.search(text)
        if fm:
            from_clause = fm.group(1)
            segments = _JOIN_SPLIT.split(from_clause)
            for seg_idx, seg in enumerate(segments):
                # each segment may hold comma-separated tables (cross join)
                seg = re.split(r"\bon\b", seg, maxsplit=1, flags=re.IGNORECASE)[0]
                for piece in seg.split(","):
                    obj_raw, alias = self._parse_obj_alias(piece)
                    if not obj_raw:
                        continue
                    resolved, status = resolve_macro_vars(obj_raw, ctx.macro_vars)
                    norm = normalize_object_name(resolved)
                    lib, member = split_libref_member(norm)
                    method = "proc_sql_from" if seg_idx == 0 else "proc_sql_join"
                    records.append(
                        Record(
                            "input_tables",
                            {
                                "source_file": doc.relative_path,
                                "line_number": stmt.line_start,
                                "context_type": "proc_sql",
                                "context_id": block.context_id,
                                "input_object_raw": obj_raw,
                                "input_object_normalized": norm,
                                "libref": lib or "",
                                "member_name": member or "",
                                "input_method": method,
                                "dataset_options_raw": "",
                                "keep_fields_from_options": "",
                                "drop_fields_from_options": "",
                                "rename_fields_from_options": "",
                                "where_from_options": "",
                                "resolution_status": status,
                                "evidence_raw": squash_ws(piece),
                            },
                        )
                    )
                    if alias:
                        records.append(
                            Record(
                                "sql_aliases",
                                {
                                    "source_file": doc.relative_path,
                                    "line_number": stmt.line_start,
                                    "context_id": block.context_id,
                                    "alias": alias,
                                    "object_raw": obj_raw,
                                    "object_normalized": norm,
                                    "evidence_raw": squash_ws(piece),
                                },
                            )
                        )
        return records

    @staticmethod
    def _parse_obj_alias(piece: str) -> tuple[str, str]:
        p = piece.strip()
        if not p:
            return "", ""
        # object as alias | object alias
        m = re.match(r"^([A-Za-z_][\w.&]*)\s+(?:as\s+)?(\w+)\s*$", p, re.IGNORECASE)
        if m:
            return m.group(1), m.group(2)
        m2 = re.match(r"^([A-Za-z_][\w.&]*)\s*$", p)
        if m2:
            return m2.group(1), ""
        return p.split()[0], ""
