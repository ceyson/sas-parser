"""Extractor registry.

``PER_DOCUMENT_EXTRACTORS`` run once per SasDocument. Aggregate builders that
require the full corpus are imported directly by the scanner.
"""
from __future__ import annotations

from .base import BaseExtractor
from .data_steps import DataStepsExtractor
from .fields import FieldsExtractor
from .features import FeaturesExtractor
from .filenames import FilenamesExtractor
from .files import FilesExtractor
from .filters import FiltersExtractor
from .formats import FormatsExtractor
from .hardcoded_values import HardcodedValuesExtractor
from .imports_exports import ImportsExportsExtractor
from .includes import IncludesExtractor
from .joins import JoinsExtractor
from .libnames import LibnamesExtractor
from .macro_variables import MacroVariablesExtractor
from .macros import MacrosExtractor
from .proc_sql import ProcSqlExtractor
from .procedures import ProceduresExtractor
from .risk_flags import RiskFlagsExtractor


def build_default_extractors() -> list[BaseExtractor]:
    return [
        FilesExtractor(),
        IncludesExtractor(),
        LibnamesExtractor(),
        FilenamesExtractor(),
        MacroVariablesExtractor(),
        MacrosExtractor(),
        DataStepsExtractor(),
        ProcSqlExtractor(),
        ProceduresExtractor(),
        FieldsExtractor(),
        FeaturesExtractor(),
        FiltersExtractor(),
        JoinsExtractor(),
        FormatsExtractor(),
        ImportsExportsExtractor(),
        HardcodedValuesExtractor(),
        RiskFlagsExtractor(),
    ]


__all__ = ["build_default_extractors", "BaseExtractor"]
