"""imports_exports.csv extractor (high priority output)."""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from ..models import Block, ParseContext, Record, SasDocument
from ..normalize import normalize_object_name
from ..utils import resolve_macro_vars, squash_ws
from .base import BaseExtractor


class ImportsExportsExtractor(BaseExtractor):
    name = "imports_exports"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        # proc import / export blocks
        for block in document.blocks:
            if block.block_type == "proc" and block.proc_name in ("import", "export"):
                records.append(self._proc(block, document, context))
        # infile / file inside data steps + ods
        for stmt in document.statements:
            low = stmt.text.lower()
            first = low.split(None, 1)[0].rstrip(";") if low.split() else ""
            if first == "infile":
                records.append(self._infile_file(stmt, document, context, "import", "infile"))
            elif first == "file" and "file=" not in low[:6]:
                # data step file statement (writing)
                if re.match(r"^\s*file\s+\S", stmt.text, re.IGNORECASE):
                    records.append(self._infile_file(stmt, document, context, "export", "file"))
            elif first == "ods" and re.search(r"\bfile\s*=", low):
                records.append(self._ods(stmt, document, context))
        return records

    def _proc(self, block: Block, doc: SasDocument, ctx: ParseContext) -> Record:
        text = block.raw_text
        direction = "import" if block.proc_name == "import" else "export"
        ds = self._kv(text, "out" if direction == "import" else "data")
        pathm = re.search(r"\b(?:datafile|outfile)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s;]+)", text, re.IGNORECASE)
        path_raw = pathm.group(1).strip("'\"") if pathm else ""
        resolved_path, status = resolve_macro_vars(path_raw, ctx.macro_vars)
        dbms = self._kv(text, "dbms")
        ds_resolved, _ = resolve_macro_vars(ds, ctx.macro_vars)
        return Record(
            "imports_exports",
            {
                "source_file": doc.relative_path,
                "line_number": block.line_start,
                "direction": direction,
                "method": f"proc_{direction}",
                "dataset_name_raw": ds,
                "dataset_name_normalized": normalize_object_name(ds_resolved),
                "file_path_raw": path_raw,
                "file_type_guess": _file_type(resolved_path or dbms),
                "dbms_guess": dbms.lower(),
                "outfile_or_infile_raw": resolved_path,
                "full_statement_raw": squash_ws(block.header),
                "resolution_status": status,
            },
        )

    def _infile_file(self, stmt, doc, ctx, direction, method) -> Record:
        arg = re.sub(rf"^\s*{method}\s+", "", stmt.text, flags=re.IGNORECASE).rstrip(";")
        tokens = arg.split()
        first_tok = tokens[0] if tokens else ""
        if first_tok and first_tok[0] in "'\"":
            # quoted physical path directly after infile/file
            qm = re.match(r"""(['"])(.*?)\1""", arg.strip())
            path_raw = qm.group(2) if qm else first_tok.strip("'\"")
        else:
            # bareword fileref (e.g. `infile rawfeed dlm=','`)
            path_raw = first_tok
        resolved, status = resolve_macro_vars(path_raw, ctx.macro_vars)
        is_fileref = bool(re.match(r"^\w+$", path_raw)) and path_raw.lower() in ctx.filerefs
        return Record(
            "imports_exports",
            {
                "source_file": doc.relative_path,
                "line_number": stmt.line_start,
                "direction": direction,
                "method": method,
                "dataset_name_raw": "",
                "dataset_name_normalized": "",
                "file_path_raw": path_raw,
                "file_type_guess": _file_type(resolved) if not is_fileref else "fileref",
                "dbms_guess": "",
                "outfile_or_infile_raw": resolved,
                "full_statement_raw": squash_ws(stmt.text),
                "resolution_status": status if not is_fileref else "resolved",
            },
        )

    def _ods(self, stmt, doc, ctx) -> Record:
        m = re.search(r"\bods\s+(\w+)", stmt.text, re.IGNORECASE)
        fmt = m.group(1).lower() if m else ""
        pm = re.search(r"\bfile\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s;]+)", stmt.text, re.IGNORECASE)
        path_raw = pm.group(1).strip("'\"") if pm else ""
        resolved, status = resolve_macro_vars(path_raw, ctx.macro_vars)
        return Record(
            "imports_exports",
            {
                "source_file": doc.relative_path,
                "line_number": stmt.line_start,
                "direction": "export",
                "method": "ods",
                "dataset_name_raw": "",
                "dataset_name_normalized": "",
                "file_path_raw": path_raw,
                "file_type_guess": fmt or _file_type(resolved),
                "dbms_guess": "",
                "outfile_or_infile_raw": resolved,
                "full_statement_raw": squash_ws(stmt.text),
                "resolution_status": status,
            },
        )

    @staticmethod
    def _kv(text: str, key: str) -> str:
        m = re.search(rf"\b{key}\s*=\s*([A-Za-z_][\w.&]*)", text, re.IGNORECASE)
        return m.group(1) if m else ""


def _file_type(s: str) -> str:
    low = (s or "").lower()
    for ext in ("xlsx", "xls", "csv", "txt", "dat", "pdf", "rtf", "json", "xml", "sas7bdat"):
        if low.endswith("." + ext) or low == ext:
            return ext
    if "csv" in low:
        return "csv"
    if "xls" in low:
        return "xlsx"
    return "unknown"
