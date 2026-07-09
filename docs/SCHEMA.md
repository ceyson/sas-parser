# Output Schemas

Authoritative source: `inventory/writers.py` (`SCHEMAS`). All 30 CSVs are always written with these exact headers, even when empty.

## 1. `file_inventory.csv`

Columns: `file_id`, `file_path`, `file_name`, `directory`, `relative_path`, `extension`, `line_count`, `comment_line_count`, `non_comment_line_count`, `blank_line_count`, `contains_macros`, `contains_proc_sql`, `contains_data_steps`, `contains_exports`, `contains_modeling_proc_guess`, `apparent_entry_point_candidate`, `file_order_guess`, `file_order_reason`, `parse_warnings_count`

## 2. `pipeline_files.csv`

Columns: `source_file`, `target_file`, `relationship_type`, `order_guess`, `evidence_raw`, `line_number`, `confidence`

## 3. `includes.csv`

Columns: `source_file`, `line_number`, `include_path_raw`, `include_path_resolved_guess`, `resolution_status`, `full_statement_raw`

## 4. `libnames.csv`

Columns: `source_file`, `line_number`, `libref`, `engine_guess`, `physical_location_raw`, `server_or_schema_guess`, `connection_detail_redacted`, `is_external_location_guess`, `is_database_connection_guess`, `is_filesystem_location_guess`, `full_statement_raw`

## 5. `filenames.csv`

Columns: `source_file`, `line_number`, `fileref`, `location_raw`, `location_type_guess`, `full_statement_raw`

## 6. `macro_variables.csv`

Columns: `source_file`, `line_number`, `macro_variable_name`, `assigned_value_raw`, `assigned_value_normalized_guess`, `value_type_guess`, `full_statement_raw`

## 7. `macros_defined.csv`

Columns: `source_file`, `line_start`, `line_end`, `macro_name`, `parameters_raw`, `macro_body_hash`, `macro_body_raw`, `purpose_guess`

## 8. `macros_called.csv`

Columns: `source_file`, `line_number`, `macro_name`, `arguments_raw`, `call_raw`, `inside_macro_definition`, `resolved_definition_file_guess`, `resolution_status`

## 9. `data_objects.csv`

Columns: `object_id`, `object_name_raw`, `object_name_normalized`, `object_type_guess`, `libref`, `member_name`, `physical_location_guess`, `persistence_guess`, `external_internal_guess`, `created_by_context_id`, `first_seen_file`, `first_seen_line`, `resolution_status`, `evidence_raw`

## 10. `input_tables.csv`

Columns: `source_file`, `line_number`, `context_type`, `context_id`, `input_object_raw`, `input_object_normalized`, `libref`, `member_name`, `input_method`, `dataset_options_raw`, `keep_fields_from_options`, `drop_fields_from_options`, `rename_fields_from_options`, `where_from_options`, `resolution_status`, `evidence_raw`

## 11. `output_tables.csv`

Columns: `source_file`, `line_number`, `context_type`, `context_id`, `output_object_raw`, `output_object_normalized`, `libref`, `member_name`, `output_method`, `overwrite_or_append_guess`, `dataset_options_raw`, `resolution_status`, `evidence_raw`

## 12. `data_movements.csv`

Columns: `movement_id`, `source_file`, `context_type`, `context_id`, `from_object`, `to_object`, `movement_type`, `line_number`, `evidence_raw`, `confidence`

## 13. `lineage_edges.csv`

Columns: `edge_id`, `source_file`, `context_type`, `context_id`, `from_object`, `to_object`, `relationship_type`, `line_number`, `evidence_raw`, `confidence`

## 14. `field_usage.csv`

Columns: `source_file`, `line_number`, `context_type`, `context_id`, `field_name`, `source_object_guess`, `table_alias_guess`, `usage_type`, `expression_raw`, `evidence_raw`, `confidence`

## 15. `features_created.csv`

Columns: `source_file`, `line_number`, `context_type`, `context_id`, `feature_name`, `expression_raw`, `normalized_expression_guess`, `source_fields_guess`, `source_objects_guess`, `feature_type_guess`, `constants_used`, `date_window_guess`, `semantic_signature_guess`, `evidence_raw`, `confidence`

## 16. `feature_equivalence_candidates.csv`

Columns: `candidate_group_id`, `feature_name_a`, `feature_name_b`, `source_file_a`, `source_file_b`, `similarity_reason`, `same_source_fields`, `similar_expression_signature`, `same_constants`, `same_date_window`, `confidence`, `review_needed`

## 17. `filters.csv`

Columns: `source_file`, `line_number`, `context_type`, `context_id`, `filter_type`, `filter_expression_raw`, `fields_used_guess`, `constants_used`, `date_window_guess`, `inclusion_exclusion_guess`, `evidence_raw`

## 18. `population_rules.csv`

Columns: `source_file`, `line_number`, `context_id`, `rule_expression_raw`, `fields_used_guess`, `constants_used`, `date_window_guess`, `rule_type_guess`, `evidence_raw`, `confidence`

## 19. `joins.csv`

Columns: `source_file`, `line_number`, `context_type`, `context_id`, `join_type_guess`, `left_or_base_object_raw`, `right_object_raw`, `left_alias`, `right_alias`, `join_condition_raw`, `by_variables`, `in_flags_raw`, `many_to_many_risk_guess`, `sort_dependency_guess`, `evidence_raw`

## 20. `sql_aliases.csv`

Columns: `source_file`, `line_number`, `context_id`, `alias`, `object_raw`, `object_normalized`, `evidence_raw`

## 21. `procedures.csv`

Columns: `source_file`, `proc_name`, `line_start`, `line_end`, `category_guess`, `input_candidates`, `output_candidates`, `by_variables`, `class_variables`, `var_variables`, `where_raw`, `raw_header`, `raw_proc_text`

## 22. `modeling_steps.csv`

Columns: `source_file`, `line_start`, `line_end`, `proc_name`, `input_dataset`, `target_or_dependent_variable`, `predictor_variables`, `class_variables`, `weight_variable`, `freq_variable`, `by_variables`, `score_output_dataset`, `model_statement_raw`, `selection_method_guess`, `ranking_or_threshold_logic_nearby`, `evidence_raw`, `confidence`

## 23. `formats.csv`

Columns: `source_file`, `line_number`, `format_name`, `format_type_guess`, `raw_mapping`, `ranges_or_values_guess`, `labels_guess`, `used_by_variable_guess`, `evidence_raw`

## 24. `labels.csv`

Columns: `source_file`, `line_number`, `context_id`, `variable_name`, `label_raw`, `evidence_raw`

## 25. `code_lists.csv`

Columns: `source_file`, `line_number`, `context_id`, `list_name_guess`, `field_name_guess`, `values_raw`, `value_count`, `used_in_feature_or_filter`, `evidence_raw`

## 26. `constants.csv`

Columns: `source_file`, `line_number`, `constant_raw`, `constant_type_guess`, `surrounding_expression`, `used_in_context_id`, `used_in_feature_or_filter_guess`, `evidence_raw`

## 27. `imports_exports.csv`

Columns: `source_file`, `line_number`, `direction`, `method`, `dataset_name_raw`, `dataset_name_normalized`, `file_path_raw`, `file_type_guess`, `dbms_guess`, `outfile_or_infile_raw`, `full_statement_raw`, `resolution_status`

## 28. `validation_checks.csv`

Columns: `source_file`, `line_number`, `context_id`, `check_type_guess`, `check_expression_raw`, `input_objects_guess`, `output_objects_guess`, `evidence_raw`

## 29. `risk_flags.csv`

Columns: `source_file`, `line_number`, `risk_type`, `risk_message`, `severity_guess`, `evidence_raw`, `review_needed`

## 30. `parse_warnings.csv`

Columns: `source_file`, `line_number`, `context_id`, `warning_type`, `warning_message`, `raw_text`

