# Concepts & Mental Model

This page explains *how the tool thinks* so the 30 CSVs make sense. Read it once;
the tutorial and schema docs will click into place afterward.

If you prefer to learn by doing, jump to [`TUTORIAL.md`](TUTORIAL.md) and refer
back here when a term is unfamiliar.

---

## 1. The layman's model

Think of the tool as a **librarian with a clipboard** walking through your SAS
code. It doesn't *run* anything — it *reads* and takes notes. Every note lands
in one of 30 spreadsheets (CSVs). The spreadsheets answer questions like:

- *"Which files are here and what's in them?"* → `file_inventory`
- *"Where does data come from and go to?"* → `input_tables`, `output_tables`,
  `data_movements`, `lineage_edges`
- *"What calculations and rules did the analysts write?"* → `features_created`,
  `filters`, `population_rules`, `constants`
- *"What should I worry about?"* → `risk_flags`, `parse_warnings`

Because the librarian is *reading and inferring*, some notes are educated
guesses. Those columns end in `_guess`, or carry a `confidence` /
`review_needed` marker. That's a feature, not a bug: it tells you exactly where
a human should look.

---

## 2. How the code is broken down (technical)

The analyzer processes each file through four layers. Understanding these layers
explains the `context_type` / `context_id` columns you'll see everywhere.

```
FILE  (e.g. 07_clean_claims_datastep.sas)
 └── STATEMENTS        ← code split on ';' (ignoring ';' inside strings/comments)
      └── BLOCKS        ← groups of statements: a DATA step, a PROC, PROC SQL, or a %MACRO
           └── the extractors read blocks + statements and emit rows
```

- **Preprocessing** (`preprocessing.py`) — blanks out comments while keeping
  line numbers intact, so every finding can cite an accurate line.
- **Statements** (`statements.py`) — splits code into statements. A `;` inside
  `'a;b'` does **not** split, because strings are respected.
- **Blocks** (`blocks.py`) — recognizes the four structural units. Each block
  gets a stable `context_id` (e.g. `datastep_000012`, `procsql_000003`). Rows
  from the same step share that id, which is how you tie a filter, a feature,
  and an output table back to the same step.

> **Why "context" matters:** a feature created in `datastep_000012` and a filter
> in the same `context_id` happened in the *same* piece of code. That linkage is
> what makes the outputs joinable.

---

## 3. Data objects & lineage

A **data object** is anything data lives in: a SAS dataset (`work.claims_raw`,
`src.claims`), an external file (`/net/input/feed.csv`), or a database table
behind a `libname`. The tool normalizes names (lowercased, options stripped) so
`WORK.Claims_Raw` and `work.claims_raw(keep=id)` refer to the same object.

Three tables describe movement, from coarse to fine:

| Table | Granularity | Answers |
| --- | --- | --- |
| `data_objects` | one row per object | "What datasets/files exist? Are they internal, external, temporary, or final?" |
| `data_movements` | one row per read/write event | "In this step, what moved and how?" |
| `lineage_edges` | directed graph edges | "What is the end-to-end flow from raw source to final output?" |

`lineage_edges` uses relationship types like `reads_from`, `creates`,
`writes_to`, `exports_to`, `imports_from`, `appends_to`. Because it's a real
directed graph (built with NetworkX), you can trace a chain:

```
src.claims ──reads_from──▶ work.claims_raw ──reads_from──▶ work.claims_clean
   ... ──▶ work.study_dedup ──▶ (proc logistic) ──▶ work.scored_logistic
```

**Persistence guess:** `work.*` objects that are read later are `intermediate`;
those never read again are likely a `final_output`. Library-based objects are
classified using their `libname` engine (database vs filesystem vs permanent).

---

## 4. Business logic: features, filters, thresholds

This is usually the highest-value output for migration.

- **`features_created`** — new columns computed from others. Each row records the
  raw expression, the source fields, and a `feature_type_guess`
  (`ratio`, `threshold_flag`, `date_difference`, `categorical_mapping`, ...) plus
  a `semantic_signature_guess` that generalizes away constants so similar logic
  can be spotted across files.
- **`feature_equivalence_candidates`** — *suggested* pairs of features that may
  be the same thing written two ways. **Always `review_needed`.** This is a hint
  to consolidate duplicate logic, never a proof.
- **`filters` / `population_rules`** — the `where`/`if`/`having`/`on` conditions
  that decide which rows survive, with the fields and constants they reference
  and an `inclusion_exclusion_guess`.
- **`constants` / `code_lists`** — the hardcoded numbers, dates, paths, and
  value lists (`in ('A','B','C')`) embedded in logic — the magic numbers a
  migration must preserve or parameterize.

---

## 5. The environment: macros, libnames, includes

Legacy SAS behavior is heavily controlled by *environment* constructs, so these
get first-class tables:

- **`macro_variables`** (`%let`), **`macros_defined`** (`%macro`),
  **`macros_called`** — including a `resolution_status` and whether a call
  resolved to a known definition. SAS keyword macros (`%if`, `%do`, `%mend`) are
  deliberately excluded from "calls".
- **`libnames` / `filenames`** — where data physically lives. Connection strings
  are **redacted** (`<REDACTED>`) before writing.
- **`includes`** (`%include`) and **`pipeline_files`** — how files chain together
  and a best-effort run order (numeric filename prefixes + include graph).

**Macro variable resolution** is best-effort. `%let year = 2024;` lets the tool
turn `claims_&year.` into `claims_2024` and mark it `fully_resolved`. Values it
can't know (set at runtime) stay visible and are marked `unresolved` or
`partially_resolved`.

---

## 6. Quality & risk

- **`validation_checks`** — QA logic the original authors wrote (`proc compare`,
  row-count checks, `%put ERROR`, `%abort`).
- **`risk_flags`** — things a reviewer should see: embedded credentials, local
  drive paths, `SELECT *`, unresolved includes/macros, many-to-many merges, and
  project-level gaps (no final output, no validation). Each has a
  `severity_guess`.
- **`parse_warnings`** — anywhere the parser was unsure (e.g. an unterminated
  block). The run never crashes; it records the problem and continues.

---

## 7. Reading conventions (important)

- **`*_guess` columns** are inferences. Verify before relying on them.
- **`resolution_status`**: `fully_resolved | partially_resolved | unresolved |
  not_attempted`.
- **`confidence`**: `high | medium | low` on heuristic rows.
- **`review_needed`**: `True` means "a human must confirm this."
- **`evidence_raw` / `*_raw`**: the original snippet, so you can always trace a
  finding back to the source line.
- **Every CSV is always written**, even when empty, with a stable header — safe
  to load in any pipeline.

Next: [`TUTORIAL.md`](TUTORIAL.md) puts these concepts to work.
