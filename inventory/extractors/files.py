"""file_inventory extractor."""
from __future__ import annotations

import re

from ..models import ParseContext, Record, SasDocument
from .base import BaseExtractor

MODELING_PROCS = {
    "logistic", "reg", "glm", "genmod", "mixed", "surveylogistic", "surveyreg",
    "hpforest", "hplogistic", "score", "rank", "discrim", "cluster",
}

_PREFIX_RE = re.compile(r"^(\d+)")


class FilesExtractor(BaseExtractor):
    name = "files"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        lines = document.lines
        line_count = len(lines)
        comment_lines = sum(1 for c in document.line_is_comment if c)
        blank_lines = sum(1 for b in document.line_is_blank if b)
        non_comment = line_count - comment_lines - blank_lines

        proc_names = {b.proc_name for b in document.blocks if b.proc_name}
        contains_macros = any(b.block_type == "macro" for b in document.blocks) or bool(
            re.search(r"%macro\b", document.raw_text, re.IGNORECASE)
        )
        contains_proc_sql = any(b.block_type == "proc_sql" for b in document.blocks)
        contains_data_steps = any(b.block_type == "data" for b in document.blocks)
        contains_exports = bool(
            re.search(r"proc\s+export|\bods\b|outfile\s*=", document.raw_text, re.IGNORECASE)
        )
        contains_modeling = bool(proc_names & MODELING_PROCS)

        name_low = document.file_name.lower()
        entry_point = bool(
            re.search(r"driver|main|run_all|pipeline|00_|_setup|setup", name_low)
        ) or bool(re.search(r"%include", document.raw_text, re.IGNORECASE))

        m = _PREFIX_RE.match(document.file_name)
        if m:
            order = int(m.group(1))
            reason = "filename_numeric_prefix"
        else:
            order = -1
            reason = "no_numeric_prefix_alpha_sort"

        row = {
            "file_id": document.file_id,
            "file_path": str(document.path),
            "file_name": document.file_name,
            "directory": document.directory,
            "relative_path": document.relative_path,
            "extension": document.extension,
            "line_count": line_count,
            "comment_line_count": comment_lines,
            "non_comment_line_count": non_comment,
            "blank_line_count": blank_lines,
            "contains_macros": contains_macros,
            "contains_proc_sql": contains_proc_sql,
            "contains_data_steps": contains_data_steps,
            "contains_exports": contains_exports,
            "contains_modeling_proc_guess": contains_modeling,
            "apparent_entry_point_candidate": entry_point,
            "file_order_guess": order,
            "file_order_reason": reason,
            "parse_warnings_count": 0,  # patched by scanner finalize
        }
        return [Record("file_inventory", row)]
