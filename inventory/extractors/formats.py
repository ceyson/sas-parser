"""formats.csv and labels.csv extractor."""
from __future__ import annotations

import re

from ..models import Block, ParseContext, Record, SasDocument
from ..utils import squash_ws
from .base import BaseExtractor

_VALUE_RE = re.compile(r"\bvalue\s+(\$?)(\w+)\s*(.*)", re.IGNORECASE | re.DOTALL)
_PICTURE_RE = re.compile(r"\bpicture\s+(\$?)(\w+)\s*(.*)", re.IGNORECASE | re.DOTALL)


class FormatsExtractor(BaseExtractor):
    name = "formats"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            if block.block_type == "proc" and block.proc_name == "format":
                records.extend(self._formats(block, document))
            # labels can appear in data steps or procs
            records.extend(self._labels(block, document))
        return records

    def _formats(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            for rx, ftype in ((_VALUE_RE, "value"), (_PICTURE_RE, "picture")):
                m = rx.match(stmt.text.strip())
                if not m:
                    continue
                is_char = m.group(1) == "$"
                name = m.group(2)
                mapping = squash_ws(m.group(3).rstrip(";"))
                labels = re.findall(r"=\s*(\"[^\"]*\"|'[^']*'|\w+)", mapping)
                out.append(
                    Record(
                        "formats",
                        {
                            "source_file": doc.relative_path,
                            "line_number": stmt.line_start,
                            "format_name": name,
                            "format_type_guess": "character" if is_char else "numeric",
                            "raw_mapping": mapping,
                            "ranges_or_values_guess": ";".join(
                                re.findall(r"([^=]+?)\s*=", mapping)
                            )[:500],
                            "labels_guess": ";".join(l.strip("'\"") for l in labels),
                            "used_by_variable_guess": "",
                            "evidence_raw": squash_ws(stmt.text)[:200],
                        },
                    )
                )
        return out

    def _labels(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            if not re.match(r"^\s*label\s+", stmt.text, re.IGNORECASE):
                continue
            body = re.sub(r"^\s*label\s+", "", stmt.text, flags=re.IGNORECASE).rstrip(";")
            for var, lbl in re.findall(r"([A-Za-z_]\w*)\s*=\s*(\"[^\"]*\"|'[^']*')", body):
                out.append(
                    Record(
                        "labels",
                        {
                            "source_file": doc.relative_path,
                            "line_number": stmt.line_start,
                            "context_id": block.context_id,
                            "variable_name": var,
                            "label_raw": lbl.strip("'\""),
                            "evidence_raw": squash_ws(stmt.text)[:200],
                        },
                    )
                )
        return out
