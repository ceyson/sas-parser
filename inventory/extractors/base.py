"""Common extractor interface."""
from __future__ import annotations

from ..models import ParseContext, Record, SasDocument


class BaseExtractor:
    """Base class for per-document extractors.

    Subclasses set ``name`` and implement :meth:`extract`. Extractors must never
    raise on malformed input; the scanner wraps calls, but extractors should
    also be defensive and emit parse warnings via ``context.add_warning``.
    """

    name: str = "base"

    def extract(self, document: SasDocument, context: ParseContext) -> list[Record]:
        raise NotImplementedError
