"""risk_flags.csv (cross-file aware) + supplementary validation_checks.

Includes:
- per-document risk scanning (hardcoded paths, credentials, unresolved macros,
  select *, local drive paths, etc.)
- cross-file risk scanning (work tables used across files, no final output,
  no validation, unresolved includes)
- global validation detection (%put ERROR, %abort, count-into checks)
"""
from __future__ import annotations

import re

from ..models import ParseContext, Record, SasDocument
from ..utils import REDACT_KEYS, RE_MACRO_VAR_REF, squash_ws
from .base import BaseExtractor

_LOCAL_DRIVE = re.compile(r"""['"][A-Za-z]:[\\/]""")
_UNC_OR_ABS = re.compile(r"""['"](?:/|\\\\)[^'"]+['"]""")


class RiskFlagsExtractor(BaseExtractor):
    """Per-document risk + validation flags."""

    name = "risk_flags"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        out: list[Record] = []
        for stmt in document.statements:
            text = stmt.text
            low = text.lower()

            if REDACT_KEYS.search(text) and re.search(r"pass|pwd|token|secret|apikey", low):
                out.append(self._flag(document, stmt.line_start, "embedded_credential_possible",
                                      "Possible embedded credential in statement", "high", text))
            if _LOCAL_DRIVE.search(text):
                out.append(self._flag(document, stmt.line_start, "local_drive_path",
                                      "Local drive path referenced (non-portable)", "high", text))
            elif _UNC_OR_ABS.search(text) and re.search(r"libname|filename|infile|file\s|outfile|datafile|%include", low):
                out.append(self._flag(document, stmt.line_start, "hardcoded_path",
                                      "Hardcoded absolute path", "medium", text))
            if re.search(r"select\s+\*", low):
                out.append(self._flag(document, stmt.line_start, "select_star",
                                      "SELECT * used; column lineage is imprecise", "medium", text))
            # unresolved macro var references
            for ref in set(RE_MACRO_VAR_REF.findall(text)):
                if ref.lower() not in context.macro_vars and not re.match(r"^\s*%let\b", text, re.IGNORECASE):
                    out.append(self._flag(document, stmt.line_start, "unresolved_macro_variable",
                                          f"Unresolved macro variable &{ref}", "medium", text))
                    break

            # validation constructs
            out.extend(self._validation(document, stmt))
        return out

    def _validation(self, document: SasDocument, stmt) -> list[Record]:
        out: list[Record] = []
        low = stmt.text.lower()
        check = None
        if re.search(r"%put\s+.*error", low):
            check = "error_abort"
        elif re.search(r"%abort", low):
            check = "error_abort"
        elif re.search(r"count\(\*\)\s+into\s*:", low) or re.search(r"count\s*>\s*1", low):
            check = "row_count"
        elif re.search(r"nmiss|missing", low):
            check = "missing_check"
        if check:
            out.append(
                Record(
                    "validation_checks",
                    {
                        "source_file": document.relative_path,
                        "line_number": stmt.line_start,
                        "context_id": "",
                        "check_type_guess": check,
                        "check_expression_raw": squash_ws(stmt.text)[:200],
                        "input_objects_guess": "",
                        "output_objects_guess": "",
                        "evidence_raw": squash_ws(stmt.text)[:200],
                    },
                )
            )
        return out

    def _flag(self, document, line, rtype, msg, severity, evidence) -> Record:
        return Record(
            "risk_flags",
            {
                "source_file": document.relative_path,
                "line_number": line,
                "risk_type": rtype,
                "risk_message": msg,
                "severity_guess": severity,
                "evidence_raw": squash_ws(evidence)[:200],
                "review_needed": True,
            },
        )


def build_cross_file_risks(records: list[Record], ctx: ParseContext,
                           documents: list[SasDocument]) -> list[Record]:
    out: list[Record] = []

    def flag(src, line, rtype, msg, severity, evidence):
        out.append(Record("risk_flags", {
            "source_file": src, "line_number": line, "risk_type": rtype,
            "risk_message": msg, "severity_guess": severity,
            "evidence_raw": evidence, "review_needed": True,
        }))

    # work tables created in one file, read in another
    created: dict[str, str] = {}
    for r in records:
        if r.output == "output_tables":
            d = r.data
            if d["output_object_normalized"].startswith("work.") or (d["libref"] == "work"):
                created.setdefault(d["output_object_normalized"], d["source_file"])
    for r in records:
        if r.output == "input_tables":
            d = r.data
            norm = d["input_object_normalized"]
            if norm in created and created[norm] != d["source_file"]:
                flag(d["source_file"], d["line_number"], "work_table_cross_file_possible",
                     f"work table {norm} created in {created[norm]} and read here", "medium",
                     d["evidence_raw"])

    # unresolved includes
    for r in records:
        if r.output == "includes" and r.data["resolution_status"] == "unresolved":
            flag(r.data["source_file"], r.data["line_number"], "unresolved_include",
                 f"Could not resolve %include target: {r.data['include_path_raw']}", "medium",
                 r.data["full_statement_raw"])

    # many-to-many merges
    for r in records:
        if r.output == "joins" and r.data.get("many_to_many_risk_guess"):
            flag(r.data["source_file"], r.data["line_number"], "many_to_many_merge_possible",
                 "Join/merge without clear key may fan out rows", "medium", r.data["evidence_raw"])

    # project-level: no obvious final output / validation
    has_export = any(r.output == "imports_exports" and r.data["direction"] == "export" for r in records)
    has_final = any(r.output == "output_tables" and not (r.data["libref"] == "work") for r in records)
    if not (has_export or has_final):
        flag("(project)", None, "no_obvious_final_output",
             "No export or permanent-library output detected", "medium", "")
    has_validation = any(r.output == "validation_checks" for r in records)
    if not has_validation:
        flag("(project)", None, "no_obvious_validation",
             "No validation/QA logic detected", "low", "")
    return out
