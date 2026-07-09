"""libname extractor -> libnames.csv."""
from __future__ import annotations

import re

from ..models import ParseContext, Record, SasDocument
from ..utils import RE_LIBNAME, redact, squash_ws
from .base import BaseExtractor

_DB_ENGINES = {"oracle", "odbc", "oledb", "teradata", "db2", "sqlsvr", "postgres", "mysql", "hadoop", "sasiola", "netezza", "greenplm", "aster"}
_KNOWN_ENGINES = _DB_ENGINES | {"base", "v9", "spde", "xlsx", "xport", "meta"}


class LibnamesExtractor(BaseExtractor):
    name = "libnames"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for stmt in document.statements:
            if not re.match(r"^\s*libname\b", stmt.text, re.IGNORECASE):
                continue
            m = RE_LIBNAME.search(stmt.text)
            if not m:
                continue
            libref = m.group(1).lower()
            rest = m.group(2).strip()
            full_raw = redact(squash_ws(stmt.text))

            engine, physical, is_work = self._parse_rest(rest)
            is_db = engine in _DB_ENGINES
            is_fs = bool(physical and ("/" in physical or "\\" in physical))
            is_external = is_fs or is_db
            schema = self._find_kv(rest, "schema") or self._find_kv(rest, "database")
            conn = self._connection_detail(rest)

            context.librefs[libref] = {
                "engine": engine,
                "is_database": is_db,
                "is_external": is_external,
                "is_work": is_work,
            }

            records.append(
                Record(
                    "libnames",
                    {
                        "source_file": document.relative_path,
                        "line_number": stmt.line_start,
                        "libref": libref,
                        "engine_guess": engine,
                        "physical_location_raw": redact(physical),
                        "server_or_schema_guess": schema,
                        "connection_detail_redacted": conn,
                        "is_external_location_guess": is_external,
                        "is_database_connection_guess": is_db,
                        "is_filesystem_location_guess": is_fs,
                        "full_statement_raw": full_raw,
                    },
                )
            )
        return records

    def _parse_rest(self, rest: str) -> tuple[str, str, bool]:
        tokens = rest.split()
        # quoted physical path
        qm = re.search(r"""(['"])(.*?)\1""", rest)
        physical = qm.group(2) if qm else ""
        engine = "unknown"
        is_work = False
        if tokens:
            first = tokens[0].strip("'\"").lower()
            if first in _KNOWN_ENGINES:
                engine = first
            elif first == "work":
                engine = "base"
                is_work = True
            elif qm and first.startswith(("'", '"')):
                engine = "base"
            elif not qm:
                # e.g. libname temp work;
                if first == "work":
                    is_work = True
                    engine = "base"
        if physical and engine == "unknown":
            engine = "base"
        return engine, physical, is_work

    @staticmethod
    def _find_kv(text: str, key: str) -> str:
        m = re.search(rf"\b{key}\s*=\s*([^\s;]+)", text, re.IGNORECASE)
        return m.group(1).strip("'\"") if m else ""

    @staticmethod
    def _connection_detail(text: str) -> str:
        detail = redact(squash_ws(text))
        return detail
