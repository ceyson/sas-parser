"""Central scanner: discover files, parse, run extractors, aggregate, write."""
from __future__ import annotations

import logging
from pathlib import Path

from .blocks import build_blocks
from .extractors import build_default_extractors
from .extractors.features import build_feature_equivalence
from .extractors.lineage import (build_data_objects, build_movements_and_edges,
                                  build_pipeline_files)
from .extractors.risk_flags import build_cross_file_risks
from .models import MacroDef, ParseContext, Record, SasDocument
from .preprocessing import preprocess
from .statements import split_statements
from .utils import (RE_LET, RE_MACRO_DEF, next_id, reset_ids,
                    resolve_macro_vars)
from .writers import write_outputs

logger = logging.getLogger(__name__)


class Scanner:
    def __init__(
        self,
        input_dir: Path,
        output_dir: Path,
        include_commented_code: bool = False,
        write_parquet: bool = False,
        write_json_summary: bool = False,
    ) -> None:
        self.input_dir = Path(input_dir)
        self.output_dir = Path(output_dir)
        self.include_commented_code = include_commented_code
        self.write_parquet = write_parquet
        self.write_json_summary = write_json_summary
        self.context = ParseContext(
            input_root=self.input_dir,
            include_commented_code=include_commented_code,
        )
        self.extractors = build_default_extractors()

    # -- file discovery / reading -----------------------------------------
    def discover(self) -> list[Path]:
        return sorted(self.input_dir.rglob("*.sas"))

    @staticmethod
    def _read_text(path: Path) -> str:
        for enc in ("utf-8", "latin-1", "cp1252"):
            try:
                return path.read_text(encoding=enc)
            except (UnicodeDecodeError, ValueError):
                continue
        return path.read_bytes().decode("utf-8", errors="replace")

    def parse_document(self, path: Path) -> SasDocument:
        raw = self._read_text(path)
        physical, code, is_comment, is_blank = preprocess(raw)
        doc = SasDocument(
            file_id=next_id("file"),
            path=path,
            input_root=self.input_dir,
            raw_text="\n".join(physical),
            lines=physical,
            code_lines=code,
            line_is_comment=is_comment,
            line_is_blank=is_blank,
        )
        doc.statements = split_statements(code)
        build_blocks(doc, self.context)
        return doc

    # -- global pre-pass ---------------------------------------------------
    def collect_global_state(self) -> None:
        """Populate macro_vars and macro_defs across all files before
        per-document extraction so value resolution works cross-file."""
        for doc in self.context.documents:
            for stmt in doc.statements:
                m = RE_LET.search(stmt.text)
                if m and stmt.text.lower().lstrip().startswith("%let"):
                    name = m.group(1).lower()
                    value = m.group(2).strip()
                    resolved, _ = resolve_macro_vars(value, self.context.macro_vars)
                    self.context.macro_vars[name] = resolved
            for block in doc.blocks:
                if block.block_type == "macro" and block.macro_name:
                    params = ""
                    dm = RE_MACRO_DEF.search(block.header)
                    if dm and dm.group(3):
                        params = dm.group(3).strip()
                    self.context.macro_defs[block.macro_name.lower()] = MacroDef(
                        name=block.macro_name,
                        parameters_raw=params,
                        body_raw=block.raw_text,
                        source_file=doc.relative_path,
                        line_start=block.line_start,
                        line_end=block.line_end,
                    )

    # -- main run ----------------------------------------------------------
    def run(self) -> dict[str, int]:
        reset_ids()
        self.context = ParseContext(
            input_root=self.input_dir,
            include_commented_code=self.include_commented_code,
        )

        paths = self.discover()
        for path in paths:
            try:
                self.context.documents.append(self.parse_document(path))
            except Exception as exc:  # never crash on one file
                logger.exception("Failed to parse %s", path)
                self.context.add_warning(
                    str(path), None, "file_parse_error",
                    f"Unhandled error parsing file: {exc}", "",
                )

        self.collect_global_state()

        records: list[Record] = []
        for doc in self.context.documents:
            for extractor in self.extractors:
                try:
                    records.extend(extractor.extract(doc, self.context))
                except Exception as exc:  # continue on extractor failure
                    logger.exception("Extractor %s failed on %s", extractor.name, doc.relative_path)
                    self.context.add_warning(
                        doc.relative_path, None, "extractor_error",
                        f"Extractor '{extractor.name}' failed: {exc}", "",
                    )

        # aggregate / cross-file passes
        try:
            records.extend(build_data_objects(records, self.context))
            records.extend(build_movements_and_edges(records, self.context))
            records.extend(build_feature_equivalence(records))
            records.extend(build_pipeline_files(records, self.context, self.context.documents))
            records.extend(build_cross_file_risks(records, self.context, self.context.documents))
        except Exception as exc:
            logger.exception("Aggregate pass failed")
            self.context.add_warning("(aggregate)", None, "aggregate_error", str(exc), "")

        grouped = self._group(records)
        grouped["parse_warnings"] = list(self.context.warnings)
        self._patch_warning_counts(grouped)

        return write_outputs(
            grouped, self.output_dir,
            write_parquet=self.write_parquet,
            write_json_summary=self.write_json_summary,
        )

    @staticmethod
    def _group(records: list[Record]) -> dict[str, list[dict]]:
        grouped: dict[str, list[dict]] = {}
        for r in records:
            grouped.setdefault(r.output, []).append(r.data)
        return grouped

    def _patch_warning_counts(self, grouped: dict[str, list[dict]]) -> None:
        counts: dict[str, int] = {}
        for w in self.context.warnings:
            counts[w["source_file"]] = counts.get(w["source_file"], 0) + 1
        for row in grouped.get("file_inventory", []):
            row["parse_warnings_count"] = counts.get(row["relative_path"], 0)
