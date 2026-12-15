#!/usr/bin/env python3
"""Generate the deterministic 505,600-row Qinglan Outdoor v2 dirty dataset into local gitignored storage."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from contextox.data_seed import DEFAULT_OUTPUT_DIR, seed_finance_ecom_v2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate ContextOx v2 enterprise-scale dirty dataset (505,600 rows across 11 tables)."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output directory for generated Parquet/CSV tables (default: {DEFAULT_OUTPUT_DIR}).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Deterministic integer seed (default: 42).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit manifest summary as JSON.",
    )
    args = parser.parse_args(argv)
    manifest = seed_finance_ecom_v2(output_dir=args.output_dir, seed=args.seed)
    if args.json:
        print(json.dumps(manifest.model_dump(), indent=2, ensure_ascii=False))
    else:
        print(
            f"Generated {manifest.total_rows:,} rows across {manifest.table_count} tables "
            f"in {manifest.elapsed_seconds:.3f}s -> {args.output_dir} "
            f"(manifest_sha256={manifest.manifest_sha256[:16]}...)"
        )
        for tbl in manifest.tables:
            print(
                f"  - {tbl.table_name:<32} {tbl.bu_id:<8} {tbl.access_tier:<20} "
                f"{tbl.row_count:>8,} rows  {tbl.format:<7} {tbl.sha256[:12]}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
