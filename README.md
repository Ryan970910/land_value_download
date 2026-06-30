# NSW Land Value Downloader

Small Python project for retrieving NSW Valuer General land value data from the SIX NSW ArcGIS REST service.

It implements the runbook retrieval steps 1 to 3:

1. Download paginated GeoJSON from `Valuation/MapServer` layers 5, 6, and 7.
2. Clean geometry, dates, money, and text.
3. Write final CSV files with the 23 kept fields plus `geom_wkt`.

Step 4 database loading is intentionally not included.

## Requirements

- Python 3.10+
- No third-party Python packages required.

## Quick sample

Fetch four records from each valuation layer and write CSVs:

```powershell
.\nsw-land-values.cmd sample --limit 4
```

On Windows, output defaults to:

```text
D:\nsw_land_value_data
```

You can override it:

```powershell
.\nsw-land-values.cmd sample --limit 4 --output-dir D:\land_value_sample
```

## Full download

This downloads about 2.9 million rows, so keep it on D: or another large data drive:

```powershell
.\nsw-land-values.cmd download --output-dir D:\nsw_land_value_data
```

Useful controls:

```powershell
.\nsw-land-values.cmd download `
  --layers 5 6 7 `
  --page-size 1000 `
  --delay-seconds 0.25 `
  --retries 5 `
  --output-dir D:\nsw_land_value_data
```

## Output files

- `nsw_land_valuation_urban.csv`
- `nsw_land_valuation_semi.csv`
- `nsw_land_valuation_rural.csv`

Columns:

```text
rid, propid, urbanity, zone_desc, address, prop_area,
val1_bd, val1_lv, val1_con,
val2_bd, val2_lv, val2_con,
val3_bd, val3_lv, val3_con,
val4_bd, val4_lv, val4_con,
val5_bd, val5_lv, val5_con,
basis_desc, Validity_d, geom_wkt
```

## Verify source counts

```powershell
.\nsw-land-values.cmd counts
```

## Run tests

From the project folder:

```powershell
C:\Users\ryan9\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe -m unittest discover -s tests
```

## Export and upload new records

The review/upload script compares the current database maximum `objectid` for each layer with the live ArcGIS source, exports only source records above that maximum, re-checks those candidate `objectid`s against the database, and then inserts only missing rows.

Set database connection details first:

```powershell
$env:PGHOST = "your_db_host"
$env:PGPORT = "5432"
$env:PGDATABASE = "your_database"
$env:PGUSER = "your_user"
$env:PGPASSWORD_KEYRING_SERVICE = "your_windows_credential_name"
$env:PGSSLMODE = "prefer"
```

Export review files without uploading:

```powershell
.\.venv\Scripts\python.exe scripts\export_new_records_review.py --no-upload
```

Export and upload new rows:

```powershell
.\.venv\Scripts\python.exe scripts\export_new_records_review.py
```

The upload path uses a PostgreSQL temporary table matching the target schema, converts values to the target column types, and inserts only rows whose `objectid` does not already exist in the target table.

If you prefer not to use the `.cmd` helper, install the package once from the project folder:

```powershell
python -m pip install -e .
python -m nsw_land_value_downloader.cli sample --limit 4
```

The runbook recorded these live counts on 2026-06-27:

- layer 5 Urban: `2,178,543`
- layer 6 Semi-Rural: `441,945`
- layer 7 Rural: `287,608`
