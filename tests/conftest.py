"""Shared pytest fixtures: run the scanner once over the synthetic corpus."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from inventory.scanner import Scanner
from inventory.writers import SCHEMAS

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_SAS = REPO_ROOT / "sample_sas"


@pytest.fixture(scope="session")
def output_dir(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("inventory_out")
    scanner = Scanner(input_dir=SAMPLE_SAS, output_dir=out, write_json_summary=True)
    scanner.run()
    return out


@pytest.fixture(scope="session")
def tables(output_dir) -> dict[str, pd.DataFrame]:
    return {name: pd.read_csv(output_dir / f"{name}.csv") for name in SCHEMAS}
