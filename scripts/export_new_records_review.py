from __future__ import annotations

import csv
import json
import os
import sys
from argparse import ArgumentParser
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_CONNECTOR_SRC = Path(r"D:\projects\db_connector\src")
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(DB_CONNECTOR_SRC))

from db_connector import DatabaseConfig, PostgresConnector  # noqa: E402
from db_connector.identifiers import quote_identifier, quote_qualified_identifier  # noqa: E402
from nsw_land_value_downloader.client import iter_features_concurrent  # noqa: E402
from nsw_land_value_downloader.schema import CSV_COLUMNS, LAYERS  # noqa: E402
from nsw_land_value_downloader.transform import feature_to_row  # noqa: E402


TABLES = {
    5: "propdb_staging.nsw_land_valuation_urban",
    6: "propdb_staging.nsw_land_valuation_semi",
    7: "propdb_staging.nsw_land_valuation_rural",
}

OUTPUT_COLUMNS = [
    "layer_id",
    "layer_name",
    "source_table",
    "objectid",
    *CSV_COLUMNS[1:],
]

DB_COLUMNS = [
    "objectid",
    "propid",
    "urbanity",
    "zone_desc",
    "address",
    "prop_area",
    "val1_bd",
    "val1_lv",
    "val1_con",
    "val2_bd",
    "val2_lv",
    "val2_con",
    "val3_bd",
    "val3_lv",
    "val3_con",
    "val4_bd",
    "val4_lv",
    "val4_con",
    "val5_bd",
    "val5_lv",
    "val5_con",
    "basis_desc",
    "validity_d",
    "wkt_geom",
]

DATE_COLUMNS = {"val1_bd", "val2_bd", "val3_bd", "val4_bd", "val5_bd", "validity_d"}
NUMERIC_COLUMNS = {"val1_lv", "val2_lv", "val3_lv", "val4_lv", "val5_lv"}


@dataclass(frozen=True)
class UploadResult:
    copied_rows: int
    inserted_rows: int
    skipped_rows: int


def apply_pg_options(args: Any) -> None:
    if args.pg_host:
        os.environ["PGHOST"] = args.pg_host
    if args.pg_port:
        os.environ["PGPORT"] = str(args.pg_port)
    if args.pg_database:
        os.environ["PGDATABASE"] = args.pg_database
    if args.pg_user:
        os.environ["PGUSER"] = args.pg_user
    if args.pg_sslmode:
        os.environ["PGSSLMODE"] = args.pg_sslmode
    if args.pg_password_keyring_service:
        os.environ["PGPASSWORD_KEYRING_SERVICE"] = args.pg_password_keyring_service
    if args.pg_password_keyring_username:
        os.environ["PGPASSWORD_KEYRING_USERNAME"] = args.pg_password_keyring_username


def validate_pg_env() -> None:
    required = ["PGHOST", "PGPORT", "PGDATABASE", "PGUSER"]
    missing = [name for name in required if not os.getenv(name)]
    has_password = bool(os.getenv("PGPASSWORD") or os.getenv("PGPASSWORD_KEYRING_SERVICE") or os.getenv("PGDSN"))
    if not has_password:
        missing.append("PGPASSWORD or PGPASSWORD_KEYRING_SERVICE")
    if missing:
        raise RuntimeError(
            "Missing PostgreSQL connection setting(s): "
            + ", ".join(missing)
            + ". Set PG* environment variables or pass the matching --pg-* options."
        )


def get_existing_objectids(connector: PostgresConnector, table: str, objectids: list[int]) -> set[int]:
    if not objectids:
        return set()
    rows = connector.fetch_all(f"select objectid from {table} where objectid = any(%s)", (objectids,))
    return {int(row[0]) for row in rows}


def parse_optional_date(value: str) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value)


def parse_optional_decimal(value: str) -> Decimal | None:
    if not value:
        return None
    return Decimal(value)


def parse_optional_int(value: str) -> int | None:
    if not value:
        return None
    return int(value)


def normalize_wkt(value: str) -> str | None:
    if not value:
        return None
    if value.startswith("POINT("):
        return "POINT " + value[5:]
    return value


def row_to_db_row(row: dict[str, str]) -> dict[str, Any]:
    return {
        "objectid": int(row["objectid"]),
        "propid": parse_optional_int(row["propid"]),
        "urbanity": row["urbanity"] or None,
        "zone_desc": row["zone_desc"] or None,
        "address": row["address"] or None,
        "prop_area": row["prop_area"] or None,
        "val1_bd": parse_optional_date(row["val1_bd"]),
        "val1_lv": parse_optional_decimal(row["val1_lv"]),
        "val1_con": row["val1_con"] or None,
        "val2_bd": parse_optional_date(row["val2_bd"]),
        "val2_lv": parse_optional_decimal(row["val2_lv"]),
        "val2_con": row["val2_con"] or None,
        "val3_bd": parse_optional_date(row["val3_bd"]),
        "val3_lv": parse_optional_decimal(row["val3_lv"]),
        "val3_con": row["val3_con"] or None,
        "val4_bd": parse_optional_date(row["val4_bd"]),
        "val4_lv": parse_optional_decimal(row["val4_lv"]),
        "val4_con": row["val4_con"] or None,
        "val5_bd": parse_optional_date(row["val5_bd"]),
        "val5_lv": parse_optional_decimal(row["val5_lv"]),
        "val5_con": row["val5_con"] or None,
        "basis_desc": row["basis_desc"] or None,
        "validity_d": parse_optional_date(row["Validity_d"]),
        "wkt_geom": normalize_wkt(row["geom_wkt"]),
    }


def validate_db_schema(connector: PostgresConnector, table: str) -> None:
    schema_name, table_name = table.split(".", 1)
    rows = connector.fetch_all(
        """
        select column_name, data_type, is_nullable
        from information_schema.columns
        where table_schema = %s and table_name = %s
        order by ordinal_position
        """,
        (schema_name, table_name),
    )
    actual = [(row[0], row[1], row[2]) for row in rows]
    expected = [
        ("objectid", "bigint", "NO"),
        ("propid", "bigint", "YES"),
        ("urbanity", "text", "YES"),
        ("zone_desc", "text", "YES"),
        ("address", "text", "YES"),
        ("prop_area", "text", "YES"),
        ("val1_bd", "date", "YES"),
        ("val1_lv", "numeric", "YES"),
        ("val1_con", "text", "YES"),
        ("val2_bd", "date", "YES"),
        ("val2_lv", "numeric", "YES"),
        ("val2_con", "text", "YES"),
        ("val3_bd", "date", "YES"),
        ("val3_lv", "numeric", "YES"),
        ("val3_con", "text", "YES"),
        ("val4_bd", "date", "YES"),
        ("val4_lv", "numeric", "YES"),
        ("val4_con", "text", "YES"),
        ("val5_bd", "date", "YES"),
        ("val5_lv", "numeric", "YES"),
        ("val5_con", "text", "YES"),
        ("basis_desc", "text", "YES"),
        ("validity_d", "date", "YES"),
        ("wkt_geom", "text", "YES"),
    ]
    if actual != expected:
        raise RuntimeError(f"Unexpected schema for {table}: {actual}")


def upload_rows(connector: PostgresConnector, table: str, rows: list[dict[str, str]], temp_table: str) -> UploadResult:
    if not rows:
        return UploadResult(copied_rows=0, inserted_rows=0, skipped_rows=0)

    validate_db_schema(connector, table)
    table_sql = quote_qualified_identifier(table)
    temp_sql = quote_identifier(temp_table)
    columns_sql = ", ".join(quote_identifier(column) for column in DB_COLUMNS)
    temp_alias_columns_sql = ", ".join(f"tmp.{quote_identifier(column)}" for column in DB_COLUMNS)
    copy_sql = f"COPY {temp_sql} ({columns_sql}) FROM STDIN"
    insert_sql = f"""
        INSERT INTO {table_sql} ({columns_sql})
        SELECT {temp_alias_columns_sql}
        FROM {temp_sql} tmp
        WHERE NOT EXISTS (
            SELECT 1
            FROM {table_sql} target
            WHERE target.objectid = tmp.objectid
        )
        ON CONFLICT (objectid) DO NOTHING
    """

    copied = 0
    with connector.connect() as conn:
        with conn.cursor() as cur:
            cur.execute(f"CREATE TEMP TABLE {temp_sql} (LIKE {table_sql} INCLUDING DEFAULTS) ON COMMIT DROP")
            with cur.copy(copy_sql) as copy:
                for row in rows:
                    db_row = row_to_db_row(row)
                    copy.write_row([db_row[column] for column in DB_COLUMNS])
                    copied += 1
            cur.execute(insert_sql)
            inserted = cur.rowcount
        conn.commit()

    return UploadResult(copied_rows=copied, inserted_rows=inserted, skipped_rows=copied - inserted)


def export_layer(
    connector: PostgresConnector,
    layer_id: int,
    output_dir: Path,
    *,
    page_size: int,
    workers: int,
    retries: int,
    delay_seconds: float,
    upload: bool,
) -> dict[str, Any]:
    layer = LAYERS[layer_id]
    table = TABLES[layer_id]
    db_count, db_min_objectid, db_max_objectid = connector.fetch_one(
        f"select count(*), min(objectid), max(objectid) from {table}"
    )
    max_objectid = int(db_max_objectid or 0)
    where = f"OBJECTID > {max_objectid}"

    candidates: list[dict[str, str]] = []
    candidate_objectids: list[int] = []
    for feature in iter_features_concurrent(
        layer_id,
        page_size=page_size,
        retries=retries,
        delay_seconds=delay_seconds,
        workers=workers,
        where=where,
    ):
        row = feature_to_row(feature)
        objectid = int(row["rid"])
        candidate_objectids.append(objectid)
        candidates.append(
            {
                "layer_id": str(layer_id),
                "layer_name": layer.name,
                "source_table": table,
                "objectid": str(objectid),
                **{column: row[column] for column in CSV_COLUMNS[1:]},
            }
        )

    existing_objectids = get_existing_objectids(connector, table, candidate_objectids)
    new_rows = [row for row in candidates if int(row["objectid"]) not in existing_objectids]

    csv_path = output_dir / f"{layer.output_stem}_new_records.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(new_rows)

    upload_result = UploadResult(copied_rows=0, inserted_rows=0, skipped_rows=0)
    if upload:
        upload_result = upload_rows(
            connector,
            table,
            new_rows,
            temp_table=f"land_value_upload_temp_layer_{layer_id}",
        )

    post_upload_count = connector.fetch_one(f"select count(*), max(objectid) from {table}")

    return {
        "layer_id": layer_id,
        "layer_name": layer.name,
        "source_table": table,
        "db_count": int(db_count),
        "db_min_objectid": int(db_min_objectid or 0),
        "db_max_objectid": max_objectid,
        "source_where": where,
        "candidate_count": len(candidates),
        "already_in_db_count": len(existing_objectids),
        "new_count": len(new_rows),
        "upload_enabled": upload,
        "upload_copied_rows": upload_result.copied_rows,
        "upload_inserted_rows": upload_result.inserted_rows,
        "upload_skipped_rows": upload_result.skipped_rows,
        "post_upload_db_count": int(post_upload_count[0]),
        "post_upload_db_max_objectid": int(post_upload_count[1] or 0),
        "csv_path": str(csv_path),
    }


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Export and upload new NSW land valuation records.")
    parser.add_argument("--no-upload", action="store_true", help="Only export review files; do not upload to PostgreSQL")
    parser.add_argument("--page-size", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument("--delay-seconds", type=float, default=0.25)
    parser.add_argument("--pg-host", help="PostgreSQL host; otherwise read PGHOST")
    parser.add_argument("--pg-port", type=int, help="PostgreSQL port; otherwise read PGPORT")
    parser.add_argument("--pg-database", help="PostgreSQL database; otherwise read PGDATABASE")
    parser.add_argument("--pg-user", help="PostgreSQL user; otherwise read PGUSER")
    parser.add_argument("--pg-sslmode", help="PostgreSQL sslmode; otherwise read PGSSLMODE")
    parser.add_argument("--pg-password-keyring-service", help="Windows Credential Manager/keyring service name")
    parser.add_argument("--pg-password-keyring-username", help="Windows Credential Manager/keyring username")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    apply_pg_options(args)
    validate_pg_env()
    output_dir = PROJECT_ROOT / "outputs" / "new_records_review"
    output_dir.mkdir(parents=True, exist_ok=True)

    connector = PostgresConnector(DatabaseConfig.from_env())
    connection = connector.fetch_one("select current_database(), current_user")
    summaries = []
    for layer_id in (5, 6, 7):
        summaries.append(
            export_layer(
                connector,
                layer_id,
                output_dir,
                page_size=args.page_size,
                workers=args.workers,
                retries=args.retries,
                delay_seconds=args.delay_seconds,
                upload=not args.no_upload,
            )
        )

    metadata = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "database": connection[0],
        "database_user": connection[1],
        "method": "For each layer, query ArcGIS for OBJECTID greater than the current DB max(objectid), then re-check those candidate objectids against the DB before exporting.",
        "database_upload_enabled": not args.no_upload,
        "upload_method": "COPY typed rows into a temporary table matching the target schema, then INSERT rows whose objectid does not already exist in the target table.",
        "summaries": summaries,
    }
    metadata_path = output_dir / "new_records_summary.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
