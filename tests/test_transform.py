import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nsw_land_value_downloader.transform import feature_to_row


class TransformTests(unittest.TestCase):
    def test_feature_to_row_cleans_runbook_sample(self):
        feature = {
            "type": "Feature",
            "id": 1,
            "geometry": {"type": "Point", "coordinates": [151.37658644202338, -32.844628774800675]},
            "properties": {
                "OBJECTID": 1,
                "propid": 158,
                "urbanity": "U",
                "zone_desc": "R2 - Low Density Residential",
                "address": "101 ABERDARE RD, ABERDARE NSW 2325    ",
                "prop_area": "1012 square metres",
                "val1_bd": "1 July 2025",
                "val1_lv": "$319,000",
                "val1_con": None,
                "val2_bd": "1 July 2024",
                "val2_lv": "$304,000",
                "val2_con": None,
                "val3_bd": "1 July 2023",
                "val3_lv": "$295,000",
                "val3_con": None,
                "val4_bd": "1 July 2022",
                "val4_lv": "$324,000",
                "val4_con": None,
                "val5_bd": "1 July 2021",
                "val5_lv": "$203,000",
                "val5_con": None,
                "basis_desc": "6A(1) - The land value is the freehold value of the land excluding any structural improvements",
                "Validity_d": "21 June 2026",
            },
        }

        row = feature_to_row(feature)

        self.assertEqual(row["rid"], "1")
        self.assertEqual(row["address"], "101 ABERDARE RD, ABERDARE NSW 2325")
        self.assertEqual(row["val1_bd"], "2025-07-01")
        self.assertEqual(row["val1_lv"], "319000")
        self.assertEqual(row["Validity_d"], "2026-06-21")
        self.assertEqual(row["geom_wkt"], "POINT(151.37658644202338 -32.844628774800675)")


if __name__ == "__main__":
    unittest.main()
