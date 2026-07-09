# Limitations & Interpretation Guide

This tool is a **static, heuristic** analyzer. It never executes SAS and cannot
know runtime behavior. Read every output as a *candidate for human review*.

## Fundamental limitations

- **No macro execution.** `%if/%do/%else`, macro-generated code, `%eval`,
  `call execute`, and `resolve()` are not evaluated. Code produced only at run
  time is invisible. `%macro` bodies are captured as text and their inner steps
  are parsed structurally, but conditional generation is not resolved.
- **Best-effort macro variable resolution.** `%let` values are substituted
  where statically known. Values set by `call symput`, `into:`, or macro logic
  are generally **not** resolved. Resolution status is always reported.
- **Path resolution is heuristic.** `%include` targets are matched by basename
  within the scanned tree. Absolute paths outside the tree, or paths built from
  unresolved macros, are reported as `unresolved`/`ambiguous`.
- **Lineage is dataflow-shaped, not proven.** Edges connect inputs to outputs
  within a step context. Row-level, conditional, or macro-driven data movement
  is not modeled. `SELECT *` makes column-level lineage imprecise (flagged).
- **Feature/filter equivalence is suggestive only.** `feature_equivalence_candidates`
  uses name, source fields, constants, date windows, and a coarse expression
  signature. It **does not** prove two features are the same. Always review.
- **Statement/comment parsing is regex-based.** Extremely unusual formatting,
  macro-quoting functions (`%str`, `%nrstr`, `%bquote`), or multi-line
  statement-style `* ...;` comments that span lines may be mis-segmented.
  Such cases surface in `parse_warnings` where detectable.

## Known heuristic behaviors

- **Comment handling.** `/* ... */` block comments are blanked across lines with
  offsets preserved. `* ...;` statement comments are detected per-line (a star
  comment whose terminating `;` is on a later line only blanks its first line).
- **Object persistence.** `work.*` objects are classified `intermediate` if read
  downstream, else `final_output`. Library-based objects use the `libname`
  engine to guess database vs filesystem vs permanent SAS library.
- **Value types.** `macro_variables.value_type_guess` is inferred from syntax
  (paths, code lists, dates, numbers). Ambiguous cases (e.g. `20240101`) default
  conservatively and should be reviewed.
- **Risk flags.** Cross-file risks (shared `work` tables, unresolved includes,
  many-to-many merges, no final output, no validation) are heuristics intended
  to prioritize review, not to assert defects.

## What this tool does well

- Deterministic, auditable, and continue-on-error: one bad file never stops the
  scan, and all 30 outputs are always produced with stable schemas.
- Strong first map of environment, data objects, lineage, features, filters,
  procedures, IO, and risks across a multi-file estate.

## Recommended workflow

1. Start with `parse_warnings.csv` and `risk_flags.csv`.
2. Use `pipeline_files.csv` + `includes.csv` to establish run order.
3. Trace data with `lineage_edges.csv` / `data_movements.csv` / `data_objects.csv`.
4. Review `features_created.csv` + `feature_equivalence_candidates.csv` and
   `filters.csv` / `population_rules.csv` for business logic.
5. Confirm anything marked `*_guess`, `review_needed`, or low `confidence`.
