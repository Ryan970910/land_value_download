"""Layer metadata and CSV schema for NSW land value retrieval."""

from __future__ import annotations

from dataclasses import dataclass


BASE_URL = "https://maps.six.nsw.gov.au/arcgis/rest/services/public/Valuation/MapServer"


@dataclass(frozen=True)
class LayerConfig:
    layer_id: int
    name: str
    output_stem: str


LAYERS: dict[int, LayerConfig] = {
    5: LayerConfig(5, "Urban", "nsw_land_valuation_urban"),
    6: LayerConfig(6, "Semi-Rural", "nsw_land_valuation_semi"),
    7: LayerConfig(7, "Rural", "nsw_land_valuation_rural"),
}


CSV_COLUMNS = [
    "rid",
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
    "Validity_d",
    "geom_wkt",
]


DATE_COLUMNS = {"val1_bd", "val2_bd", "val3_bd", "val4_bd", "val5_bd", "Validity_d"}
MONEY_COLUMNS = {"val1_lv", "val2_lv", "val3_lv", "val4_lv", "val5_lv"}

