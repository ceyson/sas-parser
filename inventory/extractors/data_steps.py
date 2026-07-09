"""DATA step input/output table extractor.

Emits input_tables (set/merge/update/modify) and output_tables (data stmt).
"""
from __future__ import annotations

import re

from ..models import Block, ParseContext, Record, SasDocument
from ..normalize import normalize_object_name, split_libref_member
from ..utils import resolve_macro_vars, squash_ws
from ._common import parse_dataset_options, split_objects
from .base import BaseExtractor

_INPUT_KEYWORDS = {
    "set": "set",
    "merge": "merge",
    "update": "update",
    "modify": "modify",
}


class DataStepsExtractor(BaseExtractor):
    name = "data_steps"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            if block.block_type != "data":
                continue
            records.extend(self._outputs(block, document, context))
            records.extend(self._inputs(block, document, context))
        return records

    def _outputs(self, block: Block, doc: SasDocument, ctx: ParseContext) -> list[Record]:
        header = block.header
        m = re.match(r"^\s*data\s+(.+?);", header, re.IGNORECASE | re.DOTALL)
        if not m:
            return []
        body = m.group(1).split("/")[0]
        out: list[Record] = []
        for name, opts in split_objects(body):
            if name.lower() in ("_null_", "_data_"):
                continue
            out.append(self._make_output(name, opts, block, doc, ctx, block.line_start))
        return out

    def _make_output(self, name, opts, block, doc, ctx, line):
        resolved, status = resolve_macro_vars(name, ctx.macro_vars)
        norm = normalize_object_name(resolved)
        lib, member = split_libref_member(norm)
        return Record(
            "output_tables",
            {
                "source_file": doc.relative_path,
                "line_number": line,
                "context_type": "data_step",
                "context_id": block.context_id,
                "output_object_raw": name,
                "output_object_normalized": norm,
                "libref": lib or "",
                "member_name": member or "",
                "output_method": "data_statement",
                "overwrite_or_append_guess": "overwrite",
                "dataset_options_raw": opts,
                "resolution_status": status,
                "evidence_raw": squash_ws(block.header),
            },
        )

    def _inputs(self, block: Block, doc: SasDocument, ctx: ParseContext) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            first = stmt.text.split(None, 1)[0].lower().rstrip(";") if stmt.text.split() else ""
            if first not in _INPUT_KEYWORDS:
                continue
            method = _INPUT_KEYWORDS[first]
            arg = re.sub(rf"^\s*{first}\s+", "", stmt.text, flags=re.IGNORECASE).rstrip(";")
            for name, opts in split_objects(arg):
                if name.lower() in ("point", "nobs", "end", "curobs"):
                    continue
                opt_map = parse_dataset_options(opts)
                resolved, status = resolve_macro_vars(name, ctx.macro_vars)
                norm = normalize_object_name(resolved)
                lib, member = split_libref_member(norm)
                out.append(
                    Record(
                        "input_tables",
                        {
                            "source_file": doc.relative_path,
                            "line_number": stmt.line_start,
                            "context_type": "data_step",
                            "context_id": block.context_id,
                            "input_object_raw": name,
                            "input_object_normalized": norm,
                            "libref": lib or "",
                            "member_name": member or "",
                            "input_method": method,
                            "dataset_options_raw": opts,
                            "keep_fields_from_options": opt_map.get("keep", ""),
                            "drop_fields_from_options": opt_map.get("drop", ""),
                            "rename_fields_from_options": opt_map.get("rename", ""),
                            "where_from_options": opt_map.get("where", ""),
                            "resolution_status": status,
                            "evidence_raw": squash_ws(stmt.text),
                        },
                    )
                )
        return out
