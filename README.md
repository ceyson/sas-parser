# SAS Code Inventory

**Understand and migrate legacy SAS without running it.** A conservative,
**static** analysis tool that reads a folder of `.sas` files and produces 30
structured CSV inventories — files, data lineage, features, filters,
procedures, IO, and risk flags — plus a parse-warning log.

> **This tool NEVER executes SAS.** It performs best-effort static analysis
> using regex and lightweight structural parsing. Every output is a
> *candidate for human review*, not a proof of behavior or semantic
> equivalence. Treat all `*_guess` columns and equivalence candidates as hints.

---

## In plain English (the layman's version)

Imagine you inherit a room full of filing cabinets (a legacy SAS codebase). No
index, no map — just hundreds of documents that reference each other in ways
nobody remembers. Before you can reorganize or move to a new system, you need to
know *what's in there*.

This tool is an **automatic librarian**. It walks through every SAS file and
writes down, in plain spreadsheets:

- **What data comes in and goes out** (which tables/files are read and written)
- **How data flows** from source to final output (the "lineage")
- **What business logic exists** — the calculated fields ("features"), the
  filters that decide which rows count, and the hardcoded numbers/thresholds
- **What could bite you** — passwords in code, hardcoded local paths, `SELECT *`,
  shared temporary tables, unresolved references (the "risk flags")

It **never runs the code** (that would be risky and often impossible outside the
original environment). It just *reads* it, like a person skimming the files —
only faster and more consistently. Because it's reading and guessing, it marks
uncertain findings so a human knows what to double-check.

**Who is this for?** Data engineers and analysts auditing or migrating SAS,
governance/risk teams, and anyone who needs a map before touching the code.

---

## The technical version

A deterministic, continue-on-error static analyzer. It tokenizes each file
(comment-aware, string-literal-aware), detects structural blocks (`data` steps,
`proc`, `proc sql`, `%macro`), runs a suite of extractors, then builds
cross-file lineage with NetworkX. Output is 30 fixed-schema CSVs. Credentials
are redacted; macro-variable resolution is best-effort with an explicit status;
heuristic fields carry confidence / `review_needed` flags. One bad file never
aborts the run.

See [`docs/CONCEPTS.md`](docs/CONCEPTS.md) for the mental model and
[`docs/TUTORIAL.md`](docs/TUTORIAL.md) for a step-by-step walkthrough.

---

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

## Quickstart

Run against the bundled synthetic corpus to see it work end-to-end:

```bash
python -m inventory.cli --input sample_sas --output ./out --write-json-summary
```

You'll see:

```
Scanned 22 .sas file(s).
Wrote 30 CSV outputs (539 total rows) to ./out
Parse warnings: 1
```

Now open `./out/` — 30 CSVs are waiting. A good first look:

```bash
column -s, -t ./out/risk_flags.csv | less -S      # what might bite you
column -s, -t ./out/lineage_edges.csv | less -S   # how data flows
cat ./out/summary.json                             # row counts per output
```

### CLI options

| Flag | Description |
| --- | --- |
| `--input` | Directory of SAS code (scanned recursively for `*.sas`). Required. |
| `--output` | Directory to write the 30 CSVs into. Required. |
| `--include-commented-code true\|false` | Include commented-out code in extraction. Default `false`. |
| `--write-parquet` | Also write `.parquet` versions (needs `pyarrow`). |
| `--write-json-summary` | Also write `summary.json` with row counts. |
| `--verbose` | Debug logging. |

Installed as a package, the same command is available as `sas-code-inventory`:

```bash
sas-code-inventory --input ./my_sas_project --output ./inventory_out
```

## What it finds — quick examples

Given this SAS (`10_feature_engineering_ratios.sas`):

```sas
data work.claims_ratios;
  set work.claims_flags;
  claim_ratio = paid_amt / allowed_amt;
  paid_pct    = 100 * (paid_amt / allowed_amt);
run;
```

`features_created.csv` captures the calculated fields and classifies them:

| feature_name | expression_raw | feature_type_guess | source_fields_guess |
| --- | --- | --- | --- |
| claim_ratio | `paid_amt / allowed_amt` | ratio | paid_amt;allowed_amt |

Given a `proc sql` join with a `where`, `filters.csv` records the population logic:

| filter_type | filter_expression_raw | inclusion_exclusion_guess |
| --- | --- | --- |
| where | `c.paid_amt > &min_paid. and c.claim_date >= "&start_date."d` | inclusion |

And `risk_flags.csv` surfaces problems for review:

| risk_type | severity_guess | source_file |
| --- | --- | --- |
| embedded_credential_possible | high | 01_libnames.sas |
| hardcoded_path | medium | 01_libnames.sas |
| select_star | medium | 05_extract_providers_sql.sas |

For a full guided tour, follow [`docs/TUTORIAL.md`](docs/TUTORIAL.md).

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

## Documentation

| Document | What it covers |
| --- | --- |
| [`docs/CONCEPTS.md`](docs/CONCEPTS.md) | The mental model: files → blocks → statements, objects, lineage, features, and how to read the outputs. Start here. |
| [`docs/TUTORIAL.md`](docs/TUTORIAL.md) | Hands-on walkthrough: run the tool, then answer real questions ("what feeds the model?", "where are the risks?") using the CSVs. |
| [`docs/SCHEMA.md`](docs/SCHEMA.md) | Exact columns for all 30 outputs (generated from the authoritative `SCHEMAS`). |
| [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) | What the tool cannot do and how to interpret `*_guess` / `review_needed` fields. |

## Limitations

See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md). In short: this is static
heuristic analysis. It does not evaluate macro logic, resolve runtime-dependent
paths, follow `call execute`, or guarantee lineage completeness. It is a strong
first map, meant to accelerate human review — not replace it.

## Suggestions & roadmap ideas

Natural next steps, roughly in priority order:

- **Lineage visualization** — export `lineage_edges.csv` to Graphviz/Mermaid or
  an interactive HTML graph so reviewers can *see* the pipeline.
- **HTML/Markdown report** — a one-page summary bundling risk flags, entry
  points, and lineage highlights for non-technical stakeholders.
- **Config file** — a `.sasinventory.toml` for custom redaction patterns,
  extra risk rules, and known library/path mappings.
- **Deeper macro handling** — optional light evaluation of `%if/%do` and
  `%str/%nrstr` quoting to reduce `unresolved` cases.
- **Diff mode** — compare two runs to see how the inventory changes across a
  refactor or migration.
- **Column-level lineage** — resolve `SELECT *` against discovered field usage
  to tighten feature/lineage precision.
- **Confidence tuning & metrics** — a small labeled benchmark to measure
  precision/recall of each extractor over time.

Contributions welcome — every extractor is self-contained in
`inventory/extractors/` and registered in `build_default_extractors()`, so
adding a new output family is a localized change plus a schema entry in
`inventory/writers.py`.
