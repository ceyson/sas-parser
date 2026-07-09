"""features_created extractor + feature_equivalence_candidates (cross-file)."""
from __future__ import annotations

import re
from itertools import combinations

from ..models import Block, ParseContext, Record, SasDocument
from ..normalize import (extract_field_names, normalize_expression,
                         semantic_signature)
from ..utils import next_id, squash_ws
from .base import BaseExtractor


class FeaturesExtractor(BaseExtractor):
    name = "features"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            if block.block_type == "data":
                records.extend(self._data_step(block, document))
            elif block.block_type == "proc_sql":
                records.extend(self._proc_sql(block, document))
        return records

    def _emit(self, doc, block, line, name, expr):
        expr = squash_ws(expr)
        ftype = _feature_type(expr)
        fields = extract_field_names(expr)
        consts = _constants(expr)
        return Record(
            "features_created",
            {
                "source_file": doc.relative_path,
                "line_number": line,
                "context_type": block.block_type,
                "context_id": block.context_id,
                "feature_name": name,
                "expression_raw": expr,
                "normalized_expression_guess": normalize_expression(expr),
                "source_fields_guess": ";".join(f for f in fields if f != name),
                "source_objects_guess": "",
                "feature_type_guess": ftype,
                "constants_used": ";".join(consts),
                "date_window_guess": _date_window(expr),
                "semantic_signature_guess": semantic_signature(expr),
                "evidence_raw": expr[:200],
                "confidence": "medium",
            },
        )

    def _data_step(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            text = stmt.text
            low = text.lower()
            first = low.split(None, 1)[0].rstrip(";") if low.split() else ""
            # if COND then VAR = VALUE;
            im = re.match(r"^\s*if\s+(.+?)\s+then\s+([A-Za-z_]\w*)\s*=\s*(.+?)\s*;",
                          text, re.IGNORECASE | re.DOTALL)
            if im:
                name = im.group(2)
                expr = f"if {im.group(1)} then {name}={im.group(3)}"
                out.append(self._emit(doc, block, stmt.line_start, name, expr))
                continue
            am = re.match(r"^\s*([A-Za-z_]\w*)\s*=\s*(.+?)\s*;\s*$", text, re.DOTALL)
            if am and first not in ("if", "where", "keep", "drop", "rename", "by",
                                    "set", "merge", "label", "format", "do",
                                    "retain", "length", "array"):
                out.append(self._emit(doc, block, stmt.line_start, am.group(1), am.group(2)))
        return out

    def _proc_sql(self, block: Block, doc: SasDocument) -> list[Record]:
        out: list[Record] = []
        for stmt in block.statements:
            for m in re.finditer(r"([^,\(]+?)\s+as\s+([A-Za-z_]\w*)", stmt.text, re.IGNORECASE):
                expr = m.group(1).strip()
                name = m.group(2)
                # skip table aliases (from ... as x) - require a function/operator
                if re.search(r"[\(\+\-\*/]|count|sum|mean|avg|min|max", expr, re.IGNORECASE):
                    out.append(self._emit(doc, block, stmt.line_start, name, expr))
        return out


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _feature_type(expr: str) -> str:
    low = expr.lower()
    if re.search(r"\bif\b.*\bthen\b", low) and re.search(r"in\s*\(", low):
        return "categorical_mapping"
    if re.search(r"\bif\b.*[<>]=?.*\bthen\b.*=\s*1", low):
        return "threshold_flag"
    if re.search(r"\bif\b.*\bin\b.*\bthen\b", low):
        return "categorical_mapping"
    if "intck" in low:
        return "date_difference"
    if "intnx" in low:
        return "date_window"
    if "coalesce" in low:
        return "coalesce"
    if re.search(r"\bcount\s*\(", low):
        return "count"
    if re.search(r"\bsum\s*\(", low):
        return "sum"
    if re.search(r"\b(mean|avg)\s*\(", low):
        return "average"
    if re.search(r"[A-Za-z_]\w*\s*/\s*[A-Za-z_]\w*", expr):
        return "ratio"
    if re.search(r"=\s*\(.*[<>].*\)", expr) or re.search(r"^\(.*[<>].*\)$", expr.strip()):
        return "threshold_flag"
    if re.search(r"\b(substr|scan|compress|upcase|lowcase|tranwrd)\b", low):
        return "text_parse"
    if re.search(r"[\+\-\*]", expr):
        return "ratio" if "/" in expr else "unknown"
    return "unknown"


def _constants(expr: str) -> list[str]:
    # numeric and quoted constants
    nums = re.findall(r"(?<![A-Za-z_])\d+(?:\.\d+)?", expr)
    quoted = re.findall(r"""(['"])(.*?)\1""", expr)
    out = list(nums) + [q[1] for q in quoted]
    return out


def _date_window(expr: str) -> str:
    m = re.search(r"intnx\s*\(\s*(['\"]?\w+['\"]?)\s*,.*?,\s*(-?\d+)", expr, re.IGNORECASE)
    if m:
        return f"{m.group(2)} {m.group(1).strip(chr(39))}"
    m2 = re.search(r"intck\s*\(\s*(['\"]?\w+['\"]?)", expr, re.IGNORECASE)
    if m2:
        return m2.group(1).strip("'\"")
    return ""


def build_feature_equivalence(records: list[Record]) -> list[Record]:
    """Cross-file: suggest candidate equivalent features. Conservative."""
    feats = [r.data for r in records if r.output == "features_created"]
    out: list[Record] = []
    for a, b in combinations(feats, 2):
        if a["feature_name"] == b["feature_name"] and a["source_file"] == b["source_file"]:
            continue
        reasons = []
        same_sig = a["semantic_signature_guess"] and (
            a["semantic_signature_guess"] == b["semantic_signature_guess"]
        )
        same_fields = a["source_fields_guess"] and (
            a["source_fields_guess"] == b["source_fields_guess"]
        )
        same_const = a["constants_used"] and a["constants_used"] == b["constants_used"]
        same_window = a["date_window_guess"] and a["date_window_guess"] == b["date_window_guess"]
        same_name = a["feature_name"].lower() == b["feature_name"].lower()
        if same_sig:
            reasons.append("similar semantic signature")
        if same_fields:
            reasons.append("same source fields")
        if same_const:
            reasons.append("same threshold")
        if same_window:
            reasons.append("same date window")
        if same_name:
            reasons.append("similar name")
        if not reasons:
            continue
        confidence = "high" if same_sig and (same_fields or same_const) else "medium" if same_sig else "low"
        out.append(
            Record(
                "feature_equivalence_candidates",
                {
                    "candidate_group_id": next_id("feq"),
                    "feature_name_a": a["feature_name"],
                    "feature_name_b": b["feature_name"],
                    "source_file_a": a["source_file"],
                    "source_file_b": b["source_file"],
                    "similarity_reason": "; ".join(reasons),
                    "same_source_fields": bool(same_fields),
                    "similar_expression_signature": bool(same_sig),
                    "same_constants": bool(same_const),
                    "same_date_window": bool(same_window),
                    "confidence": confidence,
                    "review_needed": True,
                },
            )
        )
    return out
