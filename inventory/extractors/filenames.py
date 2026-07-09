"""filename extractor -> filenames.csv."""
from __future__ import annotations

import re

from ..models import ParseContext, Record, SasDocument
from ..utils import RE_FILENAME, redact, squash_ws
from .base import BaseExtractor

_DEVICE_TYPES = {"email", "pipe", "ftp", "url", "socket", "printer", "plotter", "dummy"}


class FilenamesExtractor(BaseExtractor):
    name = "filenames"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        records: list[Record] = []
        for stmt in document.statements:
            if not re.match(r"^\s*filename\b", stmt.text, re.IGNORECASE):
                continue
            m = RE_FILENAME.search(stmt.text)
            if not m:
                continue
            fileref = m.group(1).lower()
            rest = m.group(2).strip()
            location_type, location = self._classify(rest)
            context.filerefs[fileref] = location_type
            records.append(
                Record(
                    "filenames",
                    {
                        "source_file": document.relative_path,
                        "line_number": stmt.line_start,
                        "fileref": fileref,
                        "location_raw": redact(location),
                        "location_type_guess": location_type,
                        "full_statement_raw": redact(squash_ws(stmt.text)),
                    },
                )
            )
        return records

    @staticmethod
    def _classify(rest: str) -> tuple[str, str]:
        tokens = rest.split()
        device = tokens[0].lower() if tokens else ""
        qm = re.search(r"""(['"])(.*?)\1""", rest)
        quoted = qm.group(2) if qm else ""
        if device in _DEVICE_TYPES:
            return device, quoted or rest
        if quoted:
            low = quoted.lower()
            if low.startswith(("http://", "https://")):
                return "url", quoted
            if "@" in quoted and "/" not in quoted and "\\" not in quoted:
                return "email", quoted
            if "/" in quoted or "\\" in quoted:
                return "filesystem", quoted
            return "filesystem", quoted
        return "unknown", rest
