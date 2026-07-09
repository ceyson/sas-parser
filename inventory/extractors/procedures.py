"""PROC block extractor: procedures, modeling_steps, proc outputs, validation."""
from __future__ import annotations

import re

from ..models import Block, ParseContext, Record, SasDocument
from ..normalize import normalize_object_name, split_libref_member
from ..utils import resolve_macro_vars, squash_ws
from .base import BaseExtractor

CATEGORY_MAP = {
    "logistic": "statistical_modeling", "reg": "statistical_modeling",
    "glm": "statistical_modeling", "genmod": "statistical_modeling",
    "mixed": "statistical_modeling", "surveylogistic": "statistical_modeling",
    "surveyreg": "statistical_modeling", "hplogistic": "statistical_modeling",
    "hpforest": "statistical_modeling", "discrim": "statistical_modeling",
    "rank": "scoring_or_ranking", "score": "scoring_or_ranking",
    "cluster": "scoring_or_ranking",
    "means": "descriptive_profiling", "summary": "descriptive_profiling",
    "freq": "descriptive_profiling", "univariate": "descriptive_profiling",
    "sort": "data_preparation", "transpose": "data_preparation",
    "append": "data_preparation", "sql": "data_preparation",
    "format": "data_preparation",
    "export": "reporting_output", "report": "reporting_output",
    "tabulate": "reporting_output", "print": "reporting_output",
    "datasets": "metadata_admin", "contents": "metadata_admin",
    "compare": "quality_validation",
}

MODELING_PROCS = {
    "logistic", "reg", "glm", "genmod", "mixed", "surveylogistic", "surveyreg",
    "hpforest", "hplogistic", "score", "rank", "discrim", "cluster",
}

_OUT_METHOD = {
    "sort": "proc_sort_out", "summary": "proc_summary_out",
    "means": "proc_means_out", "freq": "proc_freq_out",
    "rank": "proc_rank_out", "score": "proc_score_out",
    "export": "proc_export", "append": "proc_append_base",
}


class ProceduresExtractor(BaseExtractor):
    name = "procedures"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for block in document.blocks:
            if block.block_type != "proc" or not block.proc_name:
                continue
            proc = block.proc_name
            info = self._collect(block)
            category = CATEGORY_MAP.get(proc, "unknown")

            records.append(
                Record(
                    "procedures",
                    {
                        "source_file": document.relative_path,
                        "proc_name": proc,
                        "line_start": block.line_start,
                        "line_end": block.line_end,
                        "category_guess": category,
                        "input_candidates": ";".join(info["inputs"]),
                        "output_candidates": ";".join(info["outputs"]),
                        "by_variables": info["by"],
                        "class_variables": info["class"],
                        "var_variables": info["var"],
                        "where_raw": info["where"],
                        "raw_header": squash_ws(block.header),
                        "raw_proc_text": block.raw_text,
                    },
                )
            )

            records.extend(self._proc_inputs(block, document, context, info))
            records.extend(self._proc_outputs(block, document, context, info))
            if proc in MODELING_PROCS:
                records.append(self._modeling(block, document, context, info))
            records.extend(self._validation(block, document, info))
        return records

    def _collect(self, block: Block) -> dict:
        inputs: list[str] = []
        outputs: list[str] = []
        by = cls = var = where = ""
        weight = freq = model = ""
        # input from data= in header
        for stmt in block.statements:
            low = stmt.text.lower()
            first = low.split(None, 1)[0].rstrip(";") if low.split() else ""
            dm = re.search(r"\bdata\s*=\s*([A-Za-z_][\w.&]*)", stmt.text, re.IGNORECASE)
            if dm:
                inputs.append(dm.group(1))
            base = re.search(r"\bbase\s*=\s*([A-Za-z_][\w.&]*)", stmt.text, re.IGNORECASE)
            if base:
                inputs.append(base.group(1))
            for om in re.finditer(r"\bout\s*=\s*([A-Za-z_][\w.&]*)", stmt.text, re.IGNORECASE):
                outputs.append(om.group(1))
            om2 = re.search(r"\boutfile\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s;]+)", stmt.text, re.IGNORECASE)
            if om2:
                outputs.append(om2.group(1).strip("'\""))
            sc = re.search(r"\bscore\s*=\s*([A-Za-z_][\w.&]*)", stmt.text, re.IGNORECASE)
            if sc:
                inputs.append(sc.group(1))
            if first == "by":
                by = self._stmt_args(stmt.text, "by")
            elif first == "class":
                cls = self._stmt_args(stmt.text, "class")
            elif first == "var":
                var = self._stmt_args(stmt.text, "var")
            elif first == "weight":
                weight = self._stmt_args(stmt.text, "weight")
            elif first == "freq":
                freq = self._stmt_args(stmt.text, "freq")
            elif first == "where":
                where = self._stmt_args(stmt.text, "where")
            elif first == "model":
                model = re.sub(r"^\s*model\s+", "", stmt.text, flags=re.IGNORECASE).rstrip(";")
            wm = re.search(r"\bwhere\s*=\s*\((.*?)\)", stmt.text, re.IGNORECASE | re.DOTALL)
            if wm and not where:
                where = wm.group(1)
        return {
            "inputs": _dedup(inputs), "outputs": _dedup(outputs), "by": by,
            "class": cls, "var": var, "where": where, "weight": weight,
            "freq": freq, "model": model,
        }

    @staticmethod
    def _stmt_args(text: str, kw: str) -> str:
        s = re.sub(rf"^\s*{kw}\s+", "", text, flags=re.IGNORECASE).rstrip(";")
        s = re.split(r"/", s)[0]
        return squash_ws(s)

    def _proc_inputs(self, block, doc, ctx, info) -> list[Record]:
        """Emit input_tables for proc data=/base=/score= inputs so lineage can
        trace through procedures such as sort, rank, score, means, append."""
        out: list[Record] = []
        method = "proc_append_base" if block.proc_name == "append" else "proc_data_option"
        for obj in info["inputs"]:
            resolved, status = resolve_macro_vars(obj, ctx.macro_vars)
            norm = normalize_object_name(resolved)
            lib, member = split_libref_member(norm)
            out.append(
                Record(
                    "input_tables",
                    {
                        "source_file": doc.relative_path,
                        "line_number": block.line_start,
                        "context_type": "proc",
                        "context_id": block.context_id,
                        "input_object_raw": obj,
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
                        "evidence_raw": squash_ws(block.header),
                    },
                )
            )
        return out

    def _proc_outputs(self, block, doc, ctx, info) -> list[Record]:
        out: list[Record] = []
        method = _OUT_METHOD.get(block.proc_name, "unknown")
        for obj in info["outputs"]:
            resolved, status = resolve_macro_vars(obj, ctx.macro_vars)
            norm = normalize_object_name(resolved)
            lib, member = split_libref_member(norm)
            out.append(
                Record(
                    "output_tables",
                    {
                        "source_file": doc.relative_path,
                        "line_number": block.line_start,
                        "context_type": "proc",
                        "context_id": block.context_id,
                        "output_object_raw": obj,
                        "output_object_normalized": norm,
                        "libref": lib or "",
                        "member_name": member or "",
                        "output_method": method,
                        "overwrite_or_append_guess": "append" if block.proc_name == "append" else "overwrite",
                        "dataset_options_raw": "",
                        "resolution_status": status,
                        "evidence_raw": squash_ws(block.header),
                    },
                )
            )
        return out

    def _modeling(self, block, doc, ctx, info) -> Record:
        model = info["model"]
        target = predictors = ""
        if model and "=" in model:
            # strip response options like high_paid_flag(event='1') before split
            model_clean = re.sub(r"\([^)]*\)", "", model)
            lhs, rhs = model_clean.split("=", 1)
            target = squash_ws(lhs)
            predictors = squash_ws(re.split(r"/", rhs)[0])
        sel = ""
        sm = re.search(r"selection\s*=\s*(\w+)", model, re.IGNORECASE)
        if sm:
            sel = sm.group(1)
        score_out = ""
        for o in info["outputs"]:
            score_out = o
            break
        nearby = bool(re.search(r"\brank\b|decile|threshold|>=|<=", block.raw_text, re.IGNORECASE))
        return Record(
            "modeling_steps",
            {
                "source_file": doc.relative_path,
                "line_start": block.line_start,
                "line_end": block.line_end,
                "proc_name": block.proc_name,
                "input_dataset": info["inputs"][0] if info["inputs"] else "",
                "target_or_dependent_variable": target,
                "predictor_variables": predictors,
                "class_variables": info["class"],
                "weight_variable": info["weight"],
                "freq_variable": info["freq"],
                "by_variables": info["by"],
                "score_output_dataset": score_out,
                "model_statement_raw": model,
                "selection_method_guess": sel,
                "ranking_or_threshold_logic_nearby": nearby,
                "evidence_raw": squash_ws(block.header),
                "confidence": "high" if model or block.proc_name in ("rank", "score") else "medium",
            },
        )

    def _validation(self, block, doc, info) -> list[Record]:
        out: list[Record] = []
        proc = block.proc_name
        low = block.raw_text.lower()
        check_type = None
        if proc == "compare":
            check_type = "compare"
        elif proc == "freq" and ("dup" in low or "nlevels" in low or "/ out=" in low):
            check_type = "duplicate_check"
        elif proc in ("means", "univariate") and "nmiss" in low:
            check_type = "missing_check"
        if check_type:
            out.append(
                Record(
                    "validation_checks",
                    {
                        "source_file": doc.relative_path,
                        "line_number": block.line_start,
                        "context_id": block.context_id,
                        "check_type_guess": check_type,
                        "check_expression_raw": squash_ws(block.header),
                        "input_objects_guess": ";".join(info["inputs"]),
                        "output_objects_guess": ";".join(info["outputs"]),
                        "evidence_raw": squash_ws(block.header),
                    },
                )
            )
        return out


def _dedup(items: list[str]) -> list[str]:
    seen: list[str] = []
    for i in items:
        if i not in seen:
            seen.append(i)
    return seen
