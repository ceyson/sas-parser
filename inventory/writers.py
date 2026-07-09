"""CSV (and optional parquet / json summary) writers.

SCHEMAS defines the exact column order for every output. Every CSV is always
written, even when empty, so downstream consumers get stable headers.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

SCHEMAS: dict[str, list[str]] = {
    "file_inventory": [
        "file_id", "file_path", "file_name", "directory", "relative_path",
        "extension", "line_count", "comment_line_count", "non_comment_line_count",
        "blank_line_count", "contains_macros", "contains_proc_sql",
        "contains_data_steps", "contains_exports", "contains_modeling_proc_guess",
        "apparent_entry_point_candidate", "file_order_guess", "file_order_reason",
        "parse_warnings_count",
    ],
    "pipeline_files": [
        "source_file", "target_file", "relationship_type", "order_guess",
        "evidence_raw", "line_number", "confidence",
    ],
    "includes": [
        "source_file", "line_number", "include_path_raw",
        "include_path_resolved_guess", "resolution_status", "full_statement_raw",
    ],
    "libnames": [
        "source_file", "line_number", "libref", "engine_guess",
        "physical_location_raw", "server_or_schema_guess",
        "connection_detail_redacted", "is_external_location_guess",
        "is_database_connection_guess", "is_filesystem_location_guess",
        "full_statement_raw",
    ],
    "filenames": [
        "source_file", "line_number", "fileref", "location_raw",
        "location_type_guess", "full_statement_raw",
    ],
    "macro_variables": [
        "source_file", "line_number", "macro_variable_name", "assigned_value_raw",
        "assigned_value_normalized_guess", "value_type_guess", "full_statement_raw",
    ],
    "macros_defined": [
        "source_file", "line_start", "line_end", "macro_name", "parameters_raw",
        "macro_body_hash", "macro_body_raw", "purpose_guess",
    ],
    "macros_called": [
        "source_file", "line_number", "macro_name", "arguments_raw", "call_raw",
        "inside_macro_definition", "resolved_definition_file_guess",
        "resolution_status",
    ],
    "data_objects": [
        "object_id", "object_name_raw", "object_name_normalized",
        "object_type_guess", "libref", "member_name", "physical_location_guess",
        "persistence_guess", "external_internal_guess", "created_by_context_id",
        "first_seen_file", "first_seen_line", "resolution_status", "evidence_raw",
    ],
    "input_tables": [
        "source_file", "line_number", "context_type", "context_id",
        "input_object_raw", "input_object_normalized", "libref", "member_name",
        "input_method", "dataset_options_raw", "keep_fields_from_options",
        "drop_fields_from_options", "rename_fields_from_options",
        "where_from_options", "resolution_status", "evidence_raw",
    ],
    "output_tables": [
        "source_file", "line_number", "context_type", "context_id",
        "output_object_raw", "output_object_normalized", "libref", "member_name",
        "output_method", "overwrite_or_append_guess", "dataset_options_raw",
        "resolution_status", "evidence_raw",
    ],
    "data_movements": [
        "movement_id", "source_file", "context_type", "context_id",
        "from_object", "to_object", "movement_type", "line_number",
        "evidence_raw", "confidence",
    ],
    "lineage_edges": [
        "edge_id", "source_file", "context_type", "context_id", "from_object",
        "to_object", "relationship_type", "line_number", "evidence_raw",
        "confidence",
    ],
    "field_usage": [
        "source_file", "line_number", "context_type", "context_id", "field_name",
        "source_object_guess", "table_alias_guess", "usage_type",
        "expression_raw", "evidence_raw", "confidence",
    ],
    "features_created": [
        "source_file", "line_number", "context_type", "context_id",
        "feature_name", "expression_raw", "normalized_expression_guess",
        "source_fields_guess", "source_objects_guess", "feature_type_guess",
        "constants_used", "date_window_guess", "semantic_signature_guess",
        "evidence_raw", "confidence",
    ],
    "feature_equivalence_candidates": [
        "candidate_group_id", "feature_name_a", "feature_name_b", "source_file_a",
        "source_file_b", "similarity_reason", "same_source_fields",
        "similar_expression_signature", "same_constants", "same_date_window",
        "confidence", "review_needed",
    ],
    "filters": [
        "source_file", "line_number", "context_type", "context_id",
        "filter_type", "filter_expression_raw", "fields_used_guess",
        "constants_used", "date_window_guess", "inclusion_exclusion_guess",
        "evidence_raw",
    ],
    "population_rules": [
        "source_file", "line_number", "context_id", "rule_expression_raw",
        "fields_used_guess", "constants_used", "date_window_guess",
        "rule_type_guess", "evidence_raw", "confidence",
    ],
    "joins": [
        "source_file", "line_number", "context_type", "context_id",
        "join_type_guess", "left_or_base_object_raw", "right_object_raw",
        "left_alias", "right_alias", "join_condition_raw", "by_variables",
        "in_flags_raw", "many_to_many_risk_guess", "sort_dependency_guess",
        "evidence_raw",
    ],
    "sql_aliases": [
        "source_file", "line_number", "context_id", "alias", "object_raw",
        "object_normalized", "evidence_raw",
    ],
    "procedures": [
        "source_file", "proc_name", "line_start", "line_end", "category_guess",
        "input_candidates", "output_candidates", "by_variables",
        "class_variables", "var_variables", "where_raw", "raw_header",
        "raw_proc_text",
    ],
    "modeling_steps": [
        "source_file", "line_start", "line_end", "proc_name", "input_dataset",
        "target_or_dependent_variable", "predictor_variables", "class_variables",
        "weight_variable", "freq_variable", "by_variables",
        "score_output_dataset", "model_statement_raw", "selection_method_guess",
        "ranking_or_threshold_logic_nearby", "evidence_raw", "confidence",
    ],
    "formats": [
        "source_file", "line_number", "format_name", "format_type_guess",
        "raw_mapping", "ranges_or_values_guess", "labels_guess",
        "used_by_variable_guess", "evidence_raw",
    ],
    "labels": [
        "source_file", "line_number", "context_id", "variable_name", "label_raw",
        "evidence_raw",
    ],
    "code_lists": [
        "source_file", "line_number", "context_id", "list_name_guess",
        "field_name_guess", "values_raw", "value_count",
        "used_in_feature_or_filter", "evidence_raw",
    ],
    "constants": [
        "source_file", "line_number", "constant_raw", "constant_type_guess",
        "surrounding_expression", "used_in_context_id",
        "used_in_feature_or_filter_guess", "evidence_raw",
    ],
    "imports_exports": [
        "source_file", "line_number", "direction", "method", "dataset_name_raw",
        "dataset_name_normalized", "file_path_raw", "file_type_guess",
        "dbms_guess", "outfile_or_infile_raw", "full_statement_raw",
        "resolution_status",
    ],
    "validation_checks": [
        "source_file", "line_number", "context_id", "check_type_guess",
        "check_expression_raw", "input_objects_guess", "output_objects_guess",
        "evidence_raw",
    ],
    "risk_flags": [
        "source_file", "line_number", "risk_type", "risk_message",
        "severity_guess", "evidence_raw", "review_needed",
    ],
    "parse_warnings": [
        "source_file", "line_number", "context_id", "warning_type",
        "warning_message", "raw_text",
    ],
}


def write_outputs(
    grouped: dict[str, list[dict]],
    output_dir: Path,
    write_parquet: bool = False,
    write_json_summary: bool = False,
) -> dict[str, int]:
    """Write every schema to CSV. Returns row counts per output."""
    output_dir.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    for name, columns in SCHEMAS.items():
        rows = grouped.get(name, [])
        df = pd.DataFrame(rows, columns=columns)
        # ensure column order + presence even if rows have extra/missing keys
        df = df.reindex(columns=columns)
        csv_path = output_dir / f"{name}.csv"
        df.to_csv(csv_path, index=False)
        counts[name] = len(df)
        if write_parquet:
            try:
                df.to_parquet(output_dir / f"{name}.parquet", index=False)
            except Exception as exc:  # pragma: no cover - optional dep
                logger.warning("Parquet write failed for %s: %s", name, exc)

    if write_json_summary:
        summary = {
            "outputs": counts,
            "total_rows": sum(counts.values()),
        }
        (output_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    return counts
