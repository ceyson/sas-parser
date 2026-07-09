"""End-to-end tests against the synthetic SAS corpus."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from inventory.scanner import Scanner
from inventory.writers import SCHEMAS


def test_all_outputs_exist_with_headers(output_dir, tables):
    for name, columns in SCHEMAS.items():
        path = output_dir / f"{name}.csv"
        assert path.exists(), f"missing output {name}.csv"
        # even empty tables must expose the exact schema columns
        assert list(tables[name].columns) == columns, f"bad header for {name}"


def test_recursive_scan_finds_all_files(tables):
    df = tables["file_inventory"]
    assert len(df) >= 20
    assert df["file_name"].str.endswith(".sas").all()


def test_recursive_scan_into_subdirs(tmp_path):
    root = tmp_path / "code"
    sub = root / "nested"
    sub.mkdir(parents=True)
    (root / "a.sas").write_text("data work.a; set src.x; run;")
    (sub / "b.sas").write_text("data work.b; set work.a; run;")
    out = tmp_path / "out"
    Scanner(input_dir=root, output_dir=out).run()
    fi = pd.read_csv(out / "file_inventory.csv")
    assert set(fi["file_name"]) == {"a.sas", "b.sas"}


def test_libnames_extracted(tables):
    df = tables["libnames"]
    assert "src" in set(df["libref"])
    src = df[df["libref"] == "src"].iloc[0]
    assert src["engine_guess"] == "oracle"
    assert bool(src["is_database_connection_guess"]) is True


def test_credentials_are_redacted(tables):
    joined = " ".join(tables["libnames"].fillna("").astype(str).values.ravel())
    assert "secret123" not in joined
    assert "<REDACTED>" in joined


def test_filenames_extracted(tables):
    df = tables["filenames"]
    assert "mailout" in set(df["fileref"])
    assert "email" in set(df["location_type_guess"])


def test_macro_variables_extracted(tables):
    df = tables["macro_variables"]
    names = set(df["macro_variable_name"])
    assert {"year", "tbl", "lookback_days"} <= names


def test_macros_defined_and_called(tables):
    defined = set(tables["macros_defined"]["macro_name"])
    assert {"make_flag", "extract_year", "summarize"} <= defined
    called = set(tables["macros_called"]["macro_name"])
    assert "extract_year" in called
    # SAS keyword macros must NOT appear as user calls
    assert not ({"let", "if", "do", "mend", "put", "include"} & called)


def test_includes_extracted_and_resolved(tables):
    df = tables["includes"]
    assert len(df) >= 5
    assert (df["resolution_status"] == "resolved").any()


def test_data_step_inputs_and_outputs(tables):
    inp = tables["input_tables"]
    outp = tables["output_tables"]
    ds_inputs = inp[inp["context_type"] == "data_step"]
    assert "work.claims_raw" in set(ds_inputs["input_object_normalized"])
    assert "work.claims_clean" in set(outp["output_object_normalized"])


def test_sql_inputs_outputs_aliases(tables):
    inp = tables["input_tables"]
    outp = tables["output_tables"]
    aliases = tables["sql_aliases"]
    assert "src.claims" in set(inp["input_object_normalized"])
    assert "work.claims_raw" in set(outp["output_object_normalized"])
    amap = dict(zip(aliases["alias"], aliases["object_normalized"]))
    assert amap.get("c") == "src.claims"
    assert amap.get("p") == "src.providers"


def test_dataset_options_parsed(tables):
    inp = tables["input_tables"]
    row = inp[inp["input_object_normalized"] == "work.claims_raw"]
    row = row[row["keep_fields_from_options"].fillna("") != ""]
    assert not row.empty
    assert "where_from_options" in inp.columns
    assert (inp["where_from_options"].fillna("").str.contains("paid_amt")).any()


def test_imports_exports_extracted(tables):
    df = tables["imports_exports"]
    assert (df["direction"] == "import").any()
    assert (df["direction"] == "export").any()
    paths = " ".join(df["file_path_raw"].fillna("").astype(str))
    assert "provider_scores.xlsx" in paths


def test_features_detected(tables):
    df = tables["features_created"]
    names = set(df["feature_name"])
    assert {"high_paid_flag", "claim_ratio", "days_since_service"} <= names
    ratio = df[df["feature_name"] == "claim_ratio"].iloc[0]
    assert ratio["feature_type_guess"] == "ratio"
    dsd = df[df["feature_name"] == "days_since_service"].iloc[0]
    assert dsd["feature_type_guess"] == "date_difference"


def test_feature_equivalence_candidates(tables):
    df = tables["feature_equivalence_candidates"]
    assert bool(df["review_needed"].all()) if not df.empty else True


def test_filters_detected(tables):
    df = tables["filters"]
    types = set(df["filter_type"])
    assert {"where", "if"} & types
    assert (df["filter_expression_raw"].fillna("").str.contains("paid_amt")).any()


def test_population_rules_detected(tables):
    df = tables["population_rules"]
    assert len(df) >= 1
    assert "rule_type_guess" in df.columns


def test_joins_detected(tables):
    df = tables["joins"]
    types = set(df["join_type_guess"])
    assert "left_join" in types
    assert "data_step_merge" in types


def test_field_usage_detected(tables):
    df = tables["field_usage"]
    assert len(df) >= 20
    usages = set(df["usage_type"])
    assert {"selected", "filtered", "assigned"} & usages


def test_procedures_categorized(tables):
    df = tables["procedures"]
    cat = dict(zip(df["proc_name"], df["category_guess"]))
    assert cat.get("logistic") == "statistical_modeling"
    assert cat.get("means") == "descriptive_profiling"
    assert cat.get("sort") == "data_preparation"
    assert cat.get("export") == "reporting_output"


def test_modeling_steps_identified(tables):
    df = tables["modeling_steps"]
    procs = set(df["proc_name"])
    assert {"logistic", "reg"} <= procs
    log = df[df["proc_name"] == "logistic"].iloc[0]
    assert log["target_or_dependent_variable"] == "high_paid_flag"


def test_formats_and_labels(tables):
    fmts = tables["formats"]
    assert "paidgrp" in set(fmts["format_name"])
    labels = tables["labels"]
    assert "paid_amt" in set(labels["variable_name"])


def test_code_lists_extracted(tables):
    df = tables["code_lists"]
    assert len(df) >= 1
    assert (df["value_count"] >= 2).any()


def test_constants_extracted(tables):
    df = tables["constants"]
    types = set(df["constant_type_guess"])
    assert {"threshold", "code"} & types or "number" in types


def test_lineage_edges_produced(tables):
    df = tables["lineage_edges"]
    assert len(df) >= 5
    assert "from_object" in df.columns


def test_proc_inputs_feed_lineage(tables):
    # proc steps (e.g. proc sort out=) must contribute input_tables so lineage
    # can be traced through them
    inp = tables["input_tables"]
    assert (inp["context_type"] == "proc").any()

    le = tables["lineage_edges"]

    def upstream(obj, seen=None):
        seen = seen or set()
        for parent in le.loc[le["to_object"] == obj, "from_object"]:
            if isinstance(parent, str) and parent not in seen and parent != "(source)":
                seen.add(parent)
                upstream(parent, seen)
        return seen

    ancestors = upstream("work.study_dedup")
    # the model-training dataset must trace all the way back to the raw source
    assert "src.claims" in ancestors


def test_lineage_relationship_types_are_clean(tables):
    le = tables["lineage_edges"]
    allowed = {
        "reads_from", "writes_to", "creates", "exports_to", "imports_from",
        "joins_to", "appends_to", "scores_to",
    }
    assert set(le["relationship_type"]) <= allowed
    # no concatenated multi-object nodes
    assert not le["from_object"].fillna("").str.contains(";").any()


def test_data_objects_and_movements(tables):
    objs = tables["data_objects"]
    assert "src.claims" in set(objs["object_name_normalized"])
    movements = tables["data_movements"]
    assert len(movements) >= 1


def test_pipeline_files_produced(tables):
    df = tables["pipeline_files"]
    rels = set(df["relationship_type"])
    assert "includes" in rels
    assert "filename_order" in rels


def test_risk_flags_produced(tables):
    df = tables["risk_flags"]
    types = set(df["risk_type"])
    assert {"local_drive_path", "select_star"} & types


def test_parse_warnings_produced(tables):
    df = tables["parse_warnings"]
    assert len(df) >= 1
    assert "unterminated_block" in set(df["warning_type"])


def test_parser_does_not_crash_on_malformed(tmp_path):
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "weird.sas").write_text(
        "proc sql; create table x as select * from ;\n"
        "data ; set ; run\n"
        "%macro foo(; %mend\n"
        "libname ; where paid_amt > ;\n"
        "unterminated string 'oops\n"
    )
    out = tmp_path / "out"
    counts = Scanner(input_dir=bad, output_dir=out).run()
    # all schemas still written
    assert len(counts) == len(SCHEMAS)
    assert (out / "file_inventory.csv").exists()
