"""Cross-file lineage: data_objects, data_movements, lineage_edges, pipeline_files.

These are aggregate builders that run after per-document extraction. They
consume input_tables / output_tables / imports_exports / includes records.
NetworkX is used internally to deduplicate and validate the edge set.
"""
from __future__ import annotations

import re

import networkx as nx

from ..models import ParseContext, Record, SasDocument
from ..normalize import (external_internal_guess, object_type_guess,
                         persistence_guess, split_libref_member)
from ..utils import next_id


def _records_by_output(records: list[Record], name: str) -> list[dict]:
    return [r.data for r in records if r.output == name]


def build_data_objects(records: list[Record], ctx: ParseContext) -> list[Record]:
    objects: dict[str, dict] = {}

    def seen(norm, raw, file, line, status, context_id, evidence, created: bool):
        if not norm:
            return
        if norm not in objects:
            lib, member = split_libref_member(norm)
            objects[norm] = {
                "object_id": next_id("obj"),
                "object_name_raw": raw,
                "object_name_normalized": norm,
                "object_type_guess": object_type_guess(norm, ctx.librefs),
                "libref": lib or "",
                "member_name": member or "",
                "physical_location_guess": norm if ("/" in norm or "\\" in norm) else "",
                "persistence_guess": persistence_guess(norm, ctx.librefs),
                "external_internal_guess": external_internal_guess(norm, ctx.librefs),
                "created_by_context_id": context_id if created else "",
                "first_seen_file": file,
                "first_seen_line": line,
                "resolution_status": status,
                "evidence_raw": evidence,
            }
        elif created and not objects[norm]["created_by_context_id"]:
            objects[norm]["created_by_context_id"] = context_id

    for d in _records_by_output(records, "input_tables"):
        seen(d["input_object_normalized"], d["input_object_raw"], d["source_file"],
             d["line_number"], d["resolution_status"], d["context_id"], d["evidence_raw"], False)
    for d in _records_by_output(records, "output_tables"):
        seen(d["output_object_normalized"], d["output_object_raw"], d["source_file"],
             d["line_number"], d["resolution_status"], d["context_id"], d["evidence_raw"], True)
    for d in _records_by_output(records, "imports_exports"):
        norm = d["dataset_name_normalized"]
        if norm:
            seen(norm, d["dataset_name_raw"], d["source_file"], d["line_number"],
                 d["resolution_status"], "", d["full_statement_raw"], d["direction"] == "import")
        if d["file_path_raw"]:
            from ..normalize import normalize_object_name
            fnorm = normalize_object_name(d["outfile_or_infile_raw"] or d["file_path_raw"])
            seen(fnorm, d["file_path_raw"], d["source_file"], d["line_number"],
                 d["resolution_status"], "", d["full_statement_raw"], d["direction"] == "export")

    # mark intermediate vs final for work objects based on downstream reads
    read_names = {d["input_object_normalized"] for d in _records_by_output(records, "input_tables")}
    for norm, obj in objects.items():
        if obj["persistence_guess"] == "work_temp":
            obj["persistence_guess"] = "intermediate" if norm in read_names else "final_output"
    return [Record("data_objects", o) for o in objects.values()]


def build_movements_and_edges(records: list[Record], ctx: ParseContext) -> list[Record]:
    out: list[Record] = []
    graph = nx.MultiDiGraph()

    # group inputs/outputs by context
    inputs: dict[tuple, list[dict]] = {}
    outputs: dict[tuple, list[dict]] = {}
    for d in _records_by_output(records, "input_tables"):
        inputs.setdefault((d["source_file"], d["context_id"]), []).append(d)
    for d in _records_by_output(records, "output_tables"):
        outputs.setdefault((d["source_file"], d["context_id"]), []).append(d)

    keys = set(inputs) | set(outputs)
    for key in keys:
        ins = inputs.get(key, [])
        outs = outputs.get(key, [])
        src_file, ctx_id = key
        ctx_type = (ins or outs)[0].get("context_type", "")
        # One directed edge per (input -> output). Relationship reflects the
        # output: exports_to for external targets, appends_to for proc append,
        # otherwise reads_from (input feeds the transform that builds output).
        for i in ins:
            in_norm = i["input_object_normalized"]
            method = i.get("input_method", "")
            in_external = _is_external(in_norm, ctx)
            for o in outs or [None]:
                to_obj = o["output_object_normalized"] if o else ""
                out_external = bool(o) and (
                    _is_external(to_obj, ctx)
                    or o["output_method"] in ("proc_export", "ods_output", "ods")
                )
                if out_external:
                    mv_type, rel = "export", "exports_to"
                elif method in ("proc_append_base", "proc_append_data"):
                    mv_type, rel = "read", "appends_to"
                elif in_external:
                    mv_type, rel = "external_import", "imports_from"
                else:
                    mv_type, rel = "read", "reads_from"
                out.append(_movement(src_file, ctx_type, ctx_id, in_norm,
                                     to_obj, mv_type, i["line_number"], i["evidence_raw"]))
                if to_obj:
                    out.append(_edge(src_file, ctx_type, ctx_id, in_norm,
                                     to_obj, rel, i["line_number"], i["evidence_raw"]))
                    graph.add_edge(in_norm, to_obj, key=rel)
        # Outputs with no traceable input are "created" from an untracked source.
        if not ins:
            for o in outs:
                out.append(_movement(src_file, ctx_type, ctx_id, "",
                                     o["output_object_normalized"], "transform",
                                     o["line_number"], o["evidence_raw"]))
                out.append(_edge(src_file, ctx_type, ctx_id, "(source)",
                                 o["output_object_normalized"], "creates",
                                 o["line_number"], o["evidence_raw"]))

    # imports_exports movements
    for d in _records_by_output(records, "imports_exports"):
        frm = d["file_path_raw"] if d["direction"] == "import" else d["dataset_name_normalized"]
        to = d["dataset_name_normalized"] if d["direction"] == "import" else d["file_path_raw"]
        mv = "external_import" if d["direction"] == "import" else "export"
        out.append(_movement(d["source_file"], "proc", "", frm, to, mv, d["line_number"], d["full_statement_raw"]))
        rel = "imports_from" if d["direction"] == "import" else "exports_to"
        if frm or to:
            out.append(_edge(d["source_file"], "proc", "", frm, to, rel, d["line_number"], d["full_statement_raw"]))
    return out


def _is_external(norm: str, ctx: ParseContext) -> bool:
    if "/" in norm or "\\" in norm:
        return True
    lib, _ = split_libref_member(norm)
    if lib and ctx.librefs.get(lib, {}).get("is_database"):
        return True
    return False


def _movement(src, ctx_type, ctx_id, frm, to, mv_type, line, evidence) -> Record:
    return Record(
        "data_movements",
        {
            "movement_id": next_id("mv"),
            "source_file": src,
            "context_type": ctx_type,
            "context_id": ctx_id,
            "from_object": frm,
            "to_object": to,
            "movement_type": mv_type,
            "line_number": line,
            "evidence_raw": evidence,
            "confidence": "medium",
        },
    )


def _edge(src, ctx_type, ctx_id, frm, to, rel, line, evidence) -> Record:
    return Record(
        "lineage_edges",
        {
            "edge_id": next_id("edge"),
            "source_file": src,
            "context_type": ctx_type,
            "context_id": ctx_id,
            "from_object": frm,
            "to_object": to,
            "relationship_type": rel,
            "line_number": line,
            "evidence_raw": evidence,
            "confidence": "medium",
        },
    )


def build_pipeline_files(records: list[Record], ctx: ParseContext,
                         documents: list[SasDocument]) -> list[Record]:
    out: list[Record] = []
    by_name = {d.file_name: d for d in documents}

    # includes -> relationships
    for d in _records_by_output(records, "includes"):
        target = ""
        from pathlib import Path
        base = Path(d["include_path_resolved_guess"] or d["include_path_raw"]).name
        if base in by_name:
            target = by_name[base].relative_path
        out.append(_pf(d["source_file"], target or base, "includes",
                       -1, d["full_statement_raw"], d["line_number"],
                       "high" if target else "low"))
        if target:
            out.append(_pf(target, d["source_file"], "included_by", -1,
                           d["full_statement_raw"], d["line_number"], "high"))

    # filename order + config/entry candidates
    ordered = sorted(documents, key=lambda x: (_order(x.file_name), x.file_name))
    for i, doc in enumerate(ordered):
        low = doc.file_name.lower()
        if re.search(r"setup|libname|macro_var|config|format", low):
            out.append(_pf(doc.relative_path, "", "config_candidate", _order(doc.file_name),
                           doc.file_name, None, "medium"))
        if re.search(r"driver|main|pipeline|run_all", low) or "%include" in doc.raw_text.lower():
            out.append(_pf(doc.relative_path, "", "entry_point_candidate", _order(doc.file_name),
                           doc.file_name, None, "medium"))
        if i + 1 < len(ordered):
            nxt = ordered[i + 1]
            out.append(_pf(doc.relative_path, nxt.relative_path, "filename_order",
                           _order(doc.file_name), f"{doc.file_name} -> {nxt.file_name}",
                           None, "low"))
    return out


def _order(name: str) -> int:
    m = re.match(r"^(\d+)", name)
    return int(m.group(1)) if m else 9999


def _pf(source, target, rel, order, evidence, line, confidence) -> Record:
    return Record(
        "pipeline_files",
        {
            "source_file": source,
            "target_file": target,
            "relationship_type": rel,
            "order_guess": order,
            "evidence_raw": evidence,
            "line_number": line,
            "confidence": confidence,
        },
    )
