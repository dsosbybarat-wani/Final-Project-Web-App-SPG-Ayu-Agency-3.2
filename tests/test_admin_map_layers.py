import unittest
from types import SimpleNamespace

import pandas as pd

import reportspg


class AdminMapLayerTests(unittest.TestCase):
    def test_map_modes_select_layers_by_stable_ids(self):
        layers = [
            SimpleNamespace(id="layer_poligon_kecamatan", data={"type": "FeatureCollection"}),
            SimpleNamespace(id="layer_rute_spg", data={"route": True}),
            SimpleNamespace(id="layer_titik_spg", data={"sales": True}),
            SimpleNamespace(id="layer_titik_warkop", data={"warkop": True}),
            SimpleNamespace(id="layer_titik_supervisi", data={"supervisi": True}),
        ]

        self.assertEqual(
            {layer.id for layer in reportspg._map_layers_for_mode(layers, "Gabungan")},
            {layer.id for layer in layers},
        )
        self.assertEqual(
            {layer.id for layer in reportspg._map_layers_for_mode(layers, "Kunjungan SPG")},
            {"layer_poligon_kecamatan", "layer_rute_spg", "layer_titik_spg"},
        )
        self.assertEqual(
            {layer.id for layer in reportspg._map_layers_for_mode(layers, "Titik Warkop")},
            {"layer_poligon_kecamatan", "layer_titik_warkop"},
        )
        self.assertEqual(
            {layer.id for layer in reportspg._map_layers_for_mode(layers, "Titik Supervisi")},
            {"layer_poligon_kecamatan", "layer_titik_supervisi"},
        )

    def test_warkop_points_are_not_limited_to_scheduled_sectors(self):
        points = pd.DataFrame(
            {
                "Nama": ["Warkop A", "Warkop B"],
                "Sektor": ["Cerme", "Duduksampeyan"],
            }
        )

        visible = reportspg._filter_warkop_map_points(points, [])

        self.assertEqual(visible["Nama"].tolist(), ["Warkop A", "Warkop B"])

    def test_district_filter_includes_warkop_sectors_without_schedule(self):
        points = pd.DataFrame({"Sektor": ["Cerme", "Duduksampeyan"]})

        districts = reportspg._map_district_options([], points)

        self.assertEqual(districts, ["Cerme", "Duduksampeyan"])

    def test_supervisi_points_use_saved_coordinates_without_master_match(self):
        records = pd.DataFrame(
            [
                {
                    "Promotor": "Team Example",
                    "Warkop_LKK": "LKK baru",
                    "Waktu": "2026-12-16 10:30:00",
                    "Kota_Kab": "Gresik",
                    "Kecamatan": "Cerme",
                    "Alamat_Warkop": "Alamat contoh",
                    "Latitude": -7.23,
                    "Longitude": 112.65,
                }
            ]
        )

        points = reportspg._prepare_supervisi_lock_map_points(
            [],
            df_warkop=pd.DataFrame(columns=["Nama", "Latitude", "Longitude"]),
            df_supervisi=records,
        )

        self.assertEqual(len(points), 1)
        self.assertEqual(points.iloc[0]["Tanggal"], "2026-12-16")
        self.assertEqual(points.iloc[0]["Latitude"], -7.23)
        self.assertEqual(points.iloc[0]["Longitude"], 112.65)
        self.assertEqual(
            len(reportspg._filter_map_points_by_date(points, "2026-12-16")),
            1,
        )


if __name__ == "__main__":
    unittest.main()
