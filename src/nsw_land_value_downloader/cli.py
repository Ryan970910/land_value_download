"""Command-line entry point for NSW land value retrieval."""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path
from typing import Iterable

from .client import get_count, iter_features, iter_features_concurrent
from .schema import CSV_COLUMNS, LAYERS
from .transform import feature_to_row


def default_output_dir() -> Path:
    if os.name == "nt":
        return Path("D:/nsw_land_value_data")
    return Path.cwd() / "nsw_land_value_data"


def parse_layers(values: Iterable[str] | None) -> list[int]:
    if not values:
        return [5, 6, 7]
    layers = [int(value) for value in values]
    unknown = [layer for layer in layers if layer not in LAYERS]
    if unknown:
        raise argparse.ArgumentTypeError(f"Unsupported valuation layer(s): {unknown}")
    return layers


def write_layer_csv(
    layer_id: int,
    output_dir: Path,
    *,
    page_size: int,
    limit: int | None,
    retries: int,
    delay_seconds: float,
    workers: int = 1,
    where: str = "1=1",
) -> int:
    layer = LAYERS[layer_id]
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{layer.output_stem}.csv"

    count = 0
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        feature_iter = iter_features_concurrent if workers > 1 else iter_features
        for feature in feature_iter(
            layer_id,
            page_size=page_size,
            limit=limit,
            retries=retries,
            delay_seconds=delay_seconds,
            where=where,
            **({"workers": workers} if workers > 1 else {}),
        ):
            writer.writerow(feature_to_row(feature))
            count += 1
            if count % 10000 == 0:
                print(f"{layer.name}: wrote {count:,} rows")

    print(f"{layer.name}: wrote {count:,} rows to {output_path}")
    return count


def add_common_download_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--layers", nargs="+", default=["5", "6", "7"], help="Valuation layers to fetch: 5 6 7")
    parser.add_argument("--output-dir", type=Path, default=default_output_dir(), help="Directory for output CSV files")
    parser.add_argument("--page-size", type=int, default=1000, help="ArcGIS resultRecordCount page size")
    parser.add_argument("--delay-seconds", type=float, default=0.25, help="Delay between pages and retry backoff base")
    parser.add_argument("--retries", type=int, default=5, help="HTTP retry attempts")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent page requests per layer")
    parser.add_argument("--where", default="1=1", help="ArcGIS SQL where clause")


def command_counts(args: argparse.Namespace) -> int:
    for layer_id in parse_layers(args.layers):
        layer = LAYERS[layer_id]
        count = get_count(layer_id, retries=args.retries, delay_seconds=args.delay_seconds, where=args.where)
        print(f"{layer.layer_id} {layer.name}: {count:,}")
    return 0


def command_sample(args: argparse.Namespace) -> int:
    for layer_id in parse_layers(args.layers):
        write_layer_csv(
            layer_id,
            args.output_dir,
            page_size=args.page_size,
            limit=args.limit,
            retries=args.retries,
            delay_seconds=args.delay_seconds,
            workers=args.workers,
            where=args.where,
        )
    return 0


def command_download(args: argparse.Namespace) -> int:
    for layer_id in parse_layers(args.layers):
        write_layer_csv(
            layer_id,
            args.output_dir,
            page_size=args.page_size,
            limit=None,
            retries=args.retries,
            delay_seconds=args.delay_seconds,
            workers=args.workers,
            where=args.where,
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Download NSW land value CSVs from SIX NSW ArcGIS REST.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    counts_parser = subparsers.add_parser("counts", help="Print live feature counts for valuation layers")
    counts_parser.add_argument("--layers", nargs="+", default=["5", "6", "7"], help="Valuation layers to count")
    counts_parser.add_argument("--delay-seconds", type=float, default=0.25)
    counts_parser.add_argument("--retries", type=int, default=5)
    counts_parser.add_argument("--where", default="1=1", help="ArcGIS SQL where clause")
    counts_parser.set_defaults(func=command_counts)

    sample_parser = subparsers.add_parser("sample", help="Download a small sample from each selected layer")
    add_common_download_args(sample_parser)
    sample_parser.add_argument("--limit", type=int, default=4, help="Rows per selected layer")
    sample_parser.set_defaults(func=command_sample)

    download_parser = subparsers.add_parser("download", help="Download all rows from selected layers")
    add_common_download_args(download_parser)
    download_parser.set_defaults(func=command_download)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
