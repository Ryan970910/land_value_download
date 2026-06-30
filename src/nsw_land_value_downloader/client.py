"""ArcGIS REST client for the SIX NSW valuation service."""

from __future__ import annotations

import json
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .schema import BASE_URL


class ArcGisClientError(RuntimeError):
    """Raised when the SIX NSW ArcGIS endpoint cannot be queried."""


def _get_json(url: str, params: dict[str, Any], retries: int, delay_seconds: float) -> dict[str, Any]:
    query = urlencode(params)
    request = Request(f"{url}?{query}", headers={"User-Agent": "nsw-land-value-downloader/0.1"})

    for attempt in range(1, retries + 1):
        try:
            with urlopen(request, timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            if attempt == retries:
                raise ArcGisClientError(f"GET failed after {retries} attempts: {request.full_url}") from exc
            time.sleep(delay_seconds * attempt)

    raise ArcGisClientError(f"GET failed: {request.full_url}")


def get_count(layer_id: int, retries: int = 5, delay_seconds: float = 0.25, where: str = "1=1") -> int:
    url = f"{BASE_URL}/{layer_id}/query"
    payload = _get_json(
        url,
        {
            "where": where,
            "returnCountOnly": "true",
            "f": "json",
        },
        retries=retries,
        delay_seconds=delay_seconds,
    )
    if "count" not in payload:
        raise ArcGisClientError(f"Count response missing count: {payload}")
    return int(payload["count"])


def iter_features(
    layer_id: int,
    *,
    page_size: int = 1000,
    limit: int | None = None,
    retries: int = 5,
    delay_seconds: float = 0.25,
    where: str = "1=1",
) -> Iterator[dict[str, Any]]:
    url = f"{BASE_URL}/{layer_id}/query"
    offset = 0
    emitted = 0

    while True:
        requested = page_size if limit is None else min(page_size, limit - emitted)
        if requested <= 0:
            return

        payload = _get_json(
            url,
            {
                "where": where,
                "outFields": "*",
                "returnGeometry": "true",
                "outSR": "4326",
                "orderByFields": "OBJECTID",
                "resultOffset": str(offset),
                "resultRecordCount": str(requested),
                "f": "geojson",
            },
            retries=retries,
            delay_seconds=delay_seconds,
        )
        features = payload.get("features") or []
        for feature in features:
            yield feature
            emitted += 1
            if limit is not None and emitted >= limit:
                return

        if len(features) < requested:
            return

        offset += requested
        time.sleep(delay_seconds)


def fetch_feature_page(
    layer_id: int,
    *,
    offset: int,
    page_size: int = 1000,
    retries: int = 5,
    delay_seconds: float = 0.25,
    where: str = "1=1",
) -> list[dict[str, Any]]:
    url = f"{BASE_URL}/{layer_id}/query"
    payload = _get_json(
        url,
        {
            "where": where,
            "outFields": "*",
            "returnGeometry": "true",
            "outSR": "4326",
            "orderByFields": "OBJECTID",
            "resultOffset": str(offset),
            "resultRecordCount": str(page_size),
            "f": "geojson",
        },
        retries=retries,
        delay_seconds=delay_seconds,
    )
    return payload.get("features") or []


def iter_features_concurrent(
    layer_id: int,
    *,
    page_size: int = 1000,
    limit: int | None = None,
    retries: int = 5,
    delay_seconds: float = 0.25,
    workers: int = 4,
    where: str = "1=1",
) -> Iterator[dict[str, Any]]:
    total = get_count(layer_id, retries=retries, delay_seconds=delay_seconds, where=where)
    if limit is not None:
        total = min(total, limit)
    if total <= 0:
        return

    workers = max(1, workers)
    offsets = list(range(0, total, page_size))
    max_pending = workers * 2

    with ThreadPoolExecutor(max_workers=workers) as executor:
        pending: dict[int, Future[list[dict[str, Any]]]] = {}
        next_to_submit = 0

        def submit_more() -> None:
            nonlocal next_to_submit
            while next_to_submit < len(offsets) and len(pending) < max_pending:
                offset = offsets[next_to_submit]
                pending[offset] = executor.submit(
                    fetch_feature_page,
                    layer_id,
                    offset=offset,
                    page_size=min(page_size, total - offset),
                    retries=retries,
                    delay_seconds=delay_seconds,
                    where=where,
                )
                next_to_submit += 1

        submit_more()
        for offset in offsets:
            features = pending.pop(offset).result()
            submit_more()
            for feature in features:
                yield feature
