import unittest

import pandas as pd

import reportspg


class WarkopManagementSearchTests(unittest.TestCase):
    def test_management_view_uses_master_area_and_coordinates(self):
        master = pd.DataFrame([
            {
                "Kota": "Surabaya",
                "Kecamatan": "Sawahan",
                "Nama Warkop / LKK": "Warkop Satu",
                "Latitude": -7.25,
                "Longitude": 112.73,
            },
            {
                "Kota": "Gresik",
                "Kecamatan": "Kebomas",
                "Nama Warkop / LKK": "Warkop Dua",
                "Latitude": -7.16,
                "Longitude": 112.59,
            },
        ])
        status = pd.DataFrame([
            {
                "Kota": "Surabaya",
                "Kecamatan": "Sawahan",
                "Nama Warkop / LKK": "Warkop Satu",
                "Alamat Warkop / LKK": "Alamat 1",
                "Status Kunjungan": "Wajib",
            },
            {
                "Kota": "Gresik",
                "Kecamatan": "Kebomas",
                "Nama Warkop / LKK": "Warkop Dua",
                "Alamat Warkop / LKK": "Alamat 2",
                "Status Kunjungan": "Opsional",
            },
        ])

        view = reportspg._build_warkop_management_view(master, status)

        self.assertEqual(view.loc[0, "Daerah"], "Surabaya — Sawahan")
        self.assertEqual(view.loc[0, "Latitude"], -7.25)
        self.assertEqual(view.loc[0, "Longitude"], 112.73)
        self.assertEqual(view.loc[1, "Daerah"], "Gresik — Kebomas")

    def test_partial_name_search_is_case_insensitive_and_literal(self):
        view = pd.DataFrame({
            "Nama Warkop / LKK": ["Warkop Melati", "Warung Kopi A.B", "Kedai Satu"],
        })

        matches = reportspg._search_warkop_management_view(view, "kopi a.")

        self.assertEqual(matches["Nama Warkop / LKK"].tolist(), ["Warung Kopi A.B"])
        self.assertEqual(
            len(reportspg._search_warkop_management_view(view, "tidak ada")),
            0,
        )


if __name__ == "__main__":
    unittest.main()
