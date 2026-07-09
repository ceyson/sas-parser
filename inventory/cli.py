"""Command-line interface for sas_code_inventory."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .scanner import Scanner


def _str2bool(value: str) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y", "t")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="inventory.cli",
        description=(
            "Static inventory extractor for SAS codebases. This tool NEVER "
            "executes SAS. It emits structured CSV inventories and parse "
            "warnings for human review. Outputs are candidates, not proof of "
            "semantic equivalence."
        ),
    )
    parser.add_argument("--input", required=True, help="Path to the SAS code directory")
    parser.add_argument("--output", required=True, help="Path to write inventory CSVs")
    parser.add_argument("--write-parquet", action="store_true", help="Also write Parquet outputs")
    parser.add_argument("--write-json-summary", action="store_true", help="Also write summary.json")
    parser.add_argument(
        "--include-commented-code",
        type=_str2bool,
        default=False,
        metavar="true|false",
        help="Include commented-out code in semantic extraction (default false)",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    input_dir = Path(args.input)
    output_dir = Path(args.output)
    if not input_dir.is_dir():
        print(f"error: input directory not found: {input_dir}", file=sys.stderr)
        return 2

    scanner = Scanner(
        input_dir=input_dir,
        output_dir=output_dir,
        include_commented_code=args.include_commented_code,
        write_parquet=args.write_parquet,
        write_json_summary=args.write_json_summary,
    )
    counts = scanner.run()
    total = sum(counts.values())
    print(f"Scanned {len(scanner.context.documents)} .sas file(s).")
    print(f"Wrote {len(counts)} CSV outputs ({total} total rows) to {output_dir}")
    print(f"Parse warnings: {counts.get('parse_warnings', 0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
