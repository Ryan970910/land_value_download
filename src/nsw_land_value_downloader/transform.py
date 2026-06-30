"""Clean SIX NSW GeoJSON features into final CSV rows."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from .schema import CSV_COLUMNS, DATE_COLUMNS, MONEY_COLUMNS


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("\xa0", " ").strip()


def parse_date(value: Any) -> str:
    text = clean_text(value)
    if not text:
        return ""
    for fmt in ("%d %B %Y", "%d %b %Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"Unsupported date value: {value!r}")


def parse_money(value: Any) -> str:
    text = clean_text(value)
    if not text:
        return ""
    text = text.replace("$", "").replace(",", "").replace(" ", "")
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Unsupported money value: {value!r}") from exc
    return str(int(amount)) if amount == amount.to_integral() else format(amount, "f")


def geometry_to_wkt(geometry: dict[str, Any] | None) -> str:
    if not geometry:
        return ""
    if geometry.get("type") != "Point":
        raise ValueError(f"Unsupported geometry type: {geometry.get('type')!r}")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or len(coordinates) < 2:
        raise ValueError(f"Invalid point coordinates: {coordinates!r}")
    lng, lat = coordinates[0], coordinates[1]
    return f"POINT({lng} {lat})"


def feature_to_row(feature: dict[str, Any]) -> dict[str, str]:
    properties = feature.get("properties") or {}
    row: dict[str, str] = {}

    for column in CSV_COLUMNS:
        if column == "rid":
            value = properties.get("OBJECTID")
        elif column == "geom_wkt":
            row[column] = geometry_to_wkt(feature.get("geometry"))
            continue
        else:
            value = properties.get(column)

        if column in DATE_COLUMNS:
            row[column] = parse_date(value)
        elif column in MONEY_COLUMNS:
            row[column] = parse_money(value)
        else:
            row[column] = clean_text(value)

    return row

