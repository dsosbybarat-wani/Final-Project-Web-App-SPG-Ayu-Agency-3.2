import os
import tempfile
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

    def test_warkop_points_only_show_in_scheduled_sectors(self):
        points = pd.DataFrame(
            {
                "Nama": ["Warkop A", "Warkop B"],
                "Sektor": ["Cerme", "Duduksampeyan"],
            }
        )

        visible = reportspg._filter_warkop_map_points(points, ["Cerme"])

        self.assertEqual(visible["Nama"].tolist(), ["Warkop A"])

    def test_warkop_loader_accepts_kecamatan_master_header(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "master.xlsx")
            pd.DataFrame(
                {
                    "Kecamatan": ["Dukuh Pakis"],
                    "Nama Warkop / LKK": ["Warkop A"],
                    "Alamat Warkop / LKK": ["Jl. Contoh"],
                    "Latitude": [-7.29],
                    "Longitude": [112.69],
                }
            ).to_excel(path, index=False)

            points = reportspg.load_warkop_titik(path, os.path.getmtime(path))
            visible = reportspg._filter_warkop_map_points(points, ["Dukuh Pakis"])

        self.assertEqual(visible["Nama"].tolist(), ["Warkop A"])
        self.assertEqual(visible["Sektor"].tolist(), ["Dukuh Pakis"])

    def test_no_scheduled_sectors_means_no_warkop_points(self):
        points = pd.DataFrame(
            {
                "Nama": ["Warkop A"],
                "Sektor": ["Cerme"],
            }
        )

        visible = reportspg._filter_warkop_map_points(points, [])

        self.assertTrue(visible.empty)

    def test_selected_district_limits_schedule_sectors(self):
        slots = [
            {"team": "Team A", "kecamatan": "Dukuh Pakis"},
            {"team": "Team A", "kecamatan": "Sukomanunggal"},
        ]

        selected = reportspg._filter_schedule_slots_by_district(
            slots,
            "Dukuh Pakis",
        )

        self.assertEqual([slot["kecamatan"] for slot in selected], ["Dukuh Pakis"])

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
