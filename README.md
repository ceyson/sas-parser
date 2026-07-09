# SAS Code Inventory

A conservative, **static** inventory extractor for multi-file SAS codebases.
It reads `.sas` files and produces 30 structured CSV inventories plus a parse
warning log, to help humans understand and migrate legacy SAS pipelines.

> **This tool NEVER executes SAS.** It performs best-effort static analysis
> using regex and lightweight structural parsing. Every output is a
> *candidate for human review*, not a proof of behavior or semantic
> equivalence. Treat all `*_guess` columns and equivalence candidates as hints.

## Why

Legacy SAS estates are often large, undocumented, and full of implicit
dependencies (macro variables, `%include` chains, `work` datasets shared across
files, hardcoded thresholds). Before migrating or auditing, teams need a map of:
what runs, what reads/writes what, which features/filters/thresholds exist, and
where the risks are. This tool builds that map deterministically and auditably.

## Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# or, as a package (adds the `sas-code-inventory` command):
pip install -e .
```

Requires Python 3.11+. Core dependencies: `pandas`, `networkx`. `pytest` for
tests. `pyarrow` is optional (only for `--write-parquet`).

## Usage

```bash
python -m inventory.cli --input ./sample_sas --output ./out
```

Options:

| Flag | Description |
| --- | --- |
| `--input` | Directory of SAS code (scanned recursively for `*.sas`). Required. |
| `--output` | Directory to write the 30 CSVs into. Required. |
| `--include-commented-code true|false` | Include commented-out code in extraction. Default `false`. |
| `--write-parquet` | Also write `.parquet` versions (needs `pyarrow`). |
| `--write-json-summary` | Also write `summary.json` with row counts. |
| `--verbose` | Debug logging. |

Run against the bundled synthetic corpus to see it work end-to-end:

```bash
python -m inventory.cli --input sample_sas --output /tmp/sas_out --write-json-summary
```

## Outputs (30 CSVs)

Every CSV is always written with a stable header, even when empty.

**Files & pipeline:** `file_inventory`, `pipeline_files`, `includes`
**Environment:** `libnames`, `filenames`, `macro_variables`, `macros_defined`, `macros_called`
**Data & lineage:** `data_objects`, `input_tables`, `output_tables`, `data_movements`, `lineage_edges`
**Logic:** `field_usage`, `features_created`, `feature_equivalence_candidates`, `filters`, `population_rules`, `joins`, `sql_aliases`
**Procedures:** `procedures`, `modeling_steps`, `formats`, `labels`
**Hardcoded values:** `code_lists`, `constants`
**IO:** `imports_exports`
**Quality/risk:** `validation_checks`, `risk_flags`, `parse_warnings`

Column definitions for each file are the single source of truth in
`inventory/writers.py` (`SCHEMAS`). See `docs/SCHEMA.md` for a summary.

## Architecture

Two-pass, continue-on-error design:

1. **Parse** — each file is read (encoding-tolerant), comments are blanked while
   preserving line offsets (`preprocessing.py`), statements are split with
   literal-awareness (`statements.py`), and structural blocks (data step, proc,
   proc sql, macro) are detected (`blocks.py`).
2. **Global pre-pass** — `%let` macro variables and `%macro` definitions are
   collected across *all* files so cross-file value resolution works
   (`scanner.collect_global_state`).
3. **Per-document extraction** — each extractor in `inventory/extractors/`
   emits tagged `Record`s for its output family.
4. **Aggregate passes** — `data_objects`, `data_movements`, `lineage_edges`
   (NetworkX-backed), `feature_equivalence_candidates`, `pipeline_files`, and
   cross-file `risk_flags` are built from the collected records.
5. **Write** — `writers.py` emits all 30 CSVs with fixed schemas.

Any single file or extractor failure is caught and logged to `parse_warnings`;
the run always completes and always writes all outputs.

## Safety & conventions

- **Redaction:** credentials in `libname`/`filename`/connection strings are
  replaced with `<REDACTED>` before being written.
- **Macro resolution status:** every resolvable value carries one of
  `fully_resolved | partially_resolved | unresolved | not_attempted`.
- **Confidence & `review_needed`:** heuristic outputs carry a confidence and/or
  a `review_needed` flag. Nothing is asserted as ground truth.

## Testing

```bash
python -m pytest -q
```

The suite covers core parsing primitives (`tests/test_core_parsing.py`) and a
full end-to-end run over `sample_sas/` asserting the shape and content of every
output (`tests/test_scanner.py`).

## Limitations

See `docs/LIMITATIONS.md`. In short: this is static heuristic analysis. It does
not evaluate macro logic, resolve runtime-dependent paths, follow `call execute`,
or guarantee lineage completeness. It is a strong first map, meant to accelerate
human review — not replace it.
