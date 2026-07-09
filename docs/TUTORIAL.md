# Tutorial: From a folder of SAS to a usable map

This is a hands-on walkthrough. We'll run the tool on the bundled sample project
and then answer the questions a real migration/audit team asks. Every command
here is copy-pasteable.

New to the terminology? Skim [`CONCEPTS.md`](CONCEPTS.md) first (5 minutes).

---

## 0. Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

The repo ships with `sample_sas/` — a 22-file synthetic claims-analytics
pipeline (libnames, macros, SQL extracts, feature engineering, a logistic model,
exports, and deliberately messy "edge case" files). We'll analyze it.

---

## 1. Run the analysis

```bash
python -m inventory.cli --input sample_sas --output ./out --write-json-summary
```

Expected:

```
Scanned 22 .sas file(s).
Wrote 30 CSV outputs (539 total rows) to ./out
Parse warnings: 1
```

`./out/` now contains 30 CSVs + `summary.json`. Check the row counts:

```bash
cat ./out/summary.json
```

> **Tip:** for wide CSVs, `column -s, -t ./out/<file>.csv | less -S` gives a
> readable table in the terminal. All examples below also show a `pandas`
> version you can paste into Python.

---

## 2. Get oriented: what's in this codebase?

```bash
column -s, -t ./out/file_inventory.csv | less -S
```

Useful columns: `line_count`, `contains_data_steps`, `contains_proc_sql`,
`contains_macros`, `contains_modeling_proc_guess`,
`apparent_entry_point_candidate`, `file_order_guess`.

```python
import pandas as pd
fi = pd.read_csv("out/file_inventory.csv")
# Which file is the likely "driver" that runs the others?
print(fi[fi.apparent_entry_point_candidate][["file_name", "file_order_guess"]])
```

In the sample, `21_pipeline_driver.sas` stands out — it `%include`s the others.

---

## 3. What is the run order and how do files chain?

```python
pf = pd.read_csv("out/pipeline_files.csv")
# %include relationships (who pulls in whom)
print(pf[pf.relationship_type == "includes"][["source_file", "target_file"]])
```

Combine with `includes.csv` to see resolution status (some includes use macro
variables in their path; the tool reports whether it could resolve them).

```python
inc = pd.read_csv("out/includes.csv")
print(inc[["source_file", "include_path_raw", "resolution_status"]])
```

---

## 4. Trace the data flow (lineage)

**Question: "Where does the data that feeds the model come from?"**

Start at the model, then walk backwards through `lineage_edges`.

```python
le = pd.read_csv("out/lineage_edges.csv")
ms = pd.read_csv("out/modeling_steps.csv")

model_input = ms.loc[ms.proc_name == "logistic", "input_dataset"].iloc[0]
print("Model reads:", model_input)   # -> work.study_dedup

def upstream(obj, seen=None):
    seen = seen or set()
    parents = le.loc[le.to_object == obj, "from_object"].tolist()
    for p in parents:
        if p and p not in seen:
            seen.add(p)
            upstream(p, seen)
    return seen

print("Everything upstream of the model:")
print(sorted(upstream(model_input)))
```

This yields the chain from `src.claims` (the external source) through the
cleaning and merge steps down to `work.study_dedup`. That's your migration
dependency list for the model.

**Question: "What are the final outputs / deliverables?"**

```python
ie = pd.read_csv("out/imports_exports.csv")
print(ie[ie.direction == "export"][["method", "file_path_raw", "file_type_guess"]])
```

```
proc_export  /network/.../output/provider_scores.xlsx   xlsx
proc_export  /network/.../output/provider_summary.csv   csv
ods          /network/.../output/report.pdf             pdf
```

---

## 5. Extract the business logic

**Features (calculated columns):**

```python
feat = pd.read_csv("out/features_created.csv")
print(feat[["feature_name", "expression_raw", "feature_type_guess"]].head(10))
```

You'll see `claim_ratio = paid_amt / allowed_amt` classified as `ratio`,
`days_since_service` as `date_difference`, threshold flags as `threshold_flag`,
and so on. These are the transformations a new system must reproduce.

**Possible duplicate logic across files:**

```python
eq = pd.read_csv("out/feature_equivalence_candidates.csv")
print(eq[["feature_name_a", "feature_name_b", "similarity_reason", "confidence"]])
```

Every row is `review_needed = True`. Use it to find "the same feature written
two ways" — a common cleanup opportunity — but confirm each pair by hand.

**Filters and population rules (which rows count):**

```python
filt = pd.read_csv("out/filters.csv")
print(filt[["filter_type", "filter_expression_raw", "inclusion_exclusion_guess"]])
```

**Hardcoded values (magic numbers, code lists):**

```python
const = pd.read_csv("out/constants.csv")
print(const[const.constant_type_guess == "threshold"].head())
codes = pd.read_csv("out/code_lists.csv")
print(codes[["field_name_guess", "values_raw", "value_count"]])
```

---

## 6. Review the risks first

Before trusting anything, look at what the tool flagged.

```python
rf = pd.read_csv("out/risk_flags.csv")
print(rf[rf.severity_guess == "high"][["risk_type", "source_file", "line_number"]])
```

In the sample this catches an **embedded credential** in `01_libnames.sas` and a
**local drive path** (`C:\Users\...`) in `19_edge_cases.sas`. Medium flags
include hardcoded network paths, `SELECT *`, and many-to-many merges.

Then check where the parser itself was unsure:

```python
pw = pd.read_csv("out/parse_warnings.csv")
print(pw[["source_file", "line_number", "warning_type", "warning_message"]])
```

---

## 7. A suggested review workflow

1. **`parse_warnings.csv`** → fix/annotate anything the parser struggled with.
2. **`risk_flags.csv`** → triage high-severity items (secrets, local paths).
3. **`pipeline_files.csv` + `includes.csv`** → establish run order.
4. **`lineage_edges.csv` / `data_objects.csv`** → build the dependency map.
5. **`features_created.csv` + `filters.csv` + `constants.csv`** → capture the
   business logic to reimplement.
6. **`feature_equivalence_candidates.csv`** → consolidate duplicated logic.
7. Confirm anything marked `*_guess`, low `confidence`, or `review_needed`.

---

## 8. Point it at your own code

```bash
python -m inventory.cli --input /path/to/your/sas --output ./my_inventory
```

Tips for real codebases:

- The scan is **recursive** — point it at the project root.
- Files are read with encoding fallback (UTF-8 → Latin-1 → CP1252), so odd
  legacy encodings won't stop the run.
- A single unparseable file won't abort anything; it becomes a `parse_warnings`
  row and the other 29 outputs are still produced.
- Add `--write-parquet` if you'll load results into a data warehouse, or
  `--write-json-summary` for a quick row-count sanity check in CI.

---

## 9. Loading everything at once (handy snippet)

```python
import pandas as pd
from inventory.writers import SCHEMAS   # names of all 30 outputs

out = "out"
tables = {name: pd.read_csv(f"{out}/{name}.csv") for name in SCHEMAS}
# e.g. tables["lineage_edges"], tables["features_created"], ...
for name, df in tables.items():
    print(f"{name:35s} {len(df):>5} rows")
```

That's the whole inventory in one dictionary — join, filter, and visualize as
you like. See [`CONCEPTS.md`](CONCEPTS.md) for what each table means and
[`SCHEMA.md`](SCHEMA.md) for exact columns.
