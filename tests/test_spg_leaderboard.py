import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

import reportspg


class SpgLeaderboardTests(unittest.TestCase):
    def test_scheduled_spg_renders_with_no_sales(self):
        week_end = date(2026, 1, 9)
        workday = date(2026, 1, 3)
        sales = pd.DataFrame(
            columns=[
                "Minggu_Akhir",
                "Tanggal",
                "SPG_Key",
                "Jumlah_Bungkus",
                "Omset_Rp",
                "Nama_Konsumen",
            ]
        )
        shifts = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": week_end,
                    "SPG_Key": "ayu",
                    "Nama_SPG": "Ayu",
                    "Jumlah_Shift": 1,
                }
            ]
        )
        scheduled_days = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": week_end,
                    "Tanggal": workday,
                    "SPG_Key": "ayu",
                    "Nama_SPG": "Ayu",
                    "Target_SPG": 50,
                }
            ]
        )

        ranking, _ = reportspg._build_spg_date_range_leaderboard(
            sales, scheduled_days, workday, workday
        )

        self.assertEqual(ranking["Nama_SPG"].tolist(), ["Ayu"])
        self.assertEqual(ranking.iloc[0]["Pencapaian_Target_Persen"], 0)
        self.assertEqual(ranking.iloc[0]["Omset_Rp"], 0)
        self.assertEqual(ranking.iloc[0]["Konsumen_Beli"], 0)

    def test_rank_priority_is_target_then_daily_bundles_then_consumers(self):
        first_week = date(2026, 1, 9)
        second_week = date(2026, 1, 16)
        first_day = date(2026, 1, 3)
        second_day = date(2026, 1, 10)
        profiles = [
            ("ayu", "Ayu", first_week, first_day, 50, 90, 10, 100_000_000),
            ("bela", "Bela", first_week, first_day, 30, 30, 3, 1),
            ("citra", "Citra", first_week, first_day, 40, 40, 5, 1),
            ("dara", "Dara", first_week, first_day, 40, 40, 8, 1),
        ]
        sales_rows = []
        for spg_key, name, week, workday, _, bundles, buyers, revenue in profiles:
            for index in range(buyers):
                sales_rows.append(
                    {
                        "Minggu_Akhir": week,
                        "Tanggal": workday,
                        "SPG_Key": spg_key,
                        "Nama_SPG": name,
                        "Jumlah_Bungkus": bundles / buyers,
                        "Omset_Rp": revenue / buyers,
                        "Nama_Konsumen": f"{name} {index}",
                    }
                )
        scheduled_days = [
            {
                "SPG_Key": spg_key,
                "Nama_SPG": name,
                "Minggu_Akhir": week,
                "Tanggal": workday,
                "Target_SPG": target,
            }
            for spg_key, name, week, workday, target, _, _, _ in profiles
        ]
        scheduled_days.append(
            {
                "SPG_Key": "ayu",
                "Nama_SPG": "Ayu",
                "Minggu_Akhir": first_week,
                "Tanggal": date(2026, 1, 4),
                "Target_SPG": 25,
            }
        )
        scheduled_days.append(
            {
                "SPG_Key": "ayu",
                "Nama_SPG": "Ayu",
                "Minggu_Akhir": second_week,
                "Tanggal": second_day,
                "Target_SPG": 50,
            }
        )
        ranking, weekly_shifts = reportspg._build_spg_date_range_leaderboard(
            pd.DataFrame(sales_rows),
            pd.DataFrame(scheduled_days),
            first_day,
            second_day,
        )

        self.assertEqual(
            ranking["Nama_SPG"].tolist(), ["Dara", "Citra", "Bela", "Ayu"]
        )
        ayu = ranking.set_index("Nama_SPG").loc["Ayu"]
        self.assertEqual(ayu["Pencapaian_Target_Persen"], 72)
        self.assertEqual(ayu["Minggu_Berjadwal"], 2)
        self.assertEqual(ayu["Hari_Berjadwal"], 3)
        self.assertEqual(ayu["Omset_Bungkus"], 90)
        self.assertEqual(ayu["Konsumen_Beli"], 10)
        self.assertEqual(ayu["Omset_Rp"], 100_000_000)
        ayu_week_shifts = weekly_shifts[
            weekly_shifts["SPG_Key"] == "ayu"
        ].set_index("Minggu_Akhir")["Jumlah_Shift"]
        self.assertEqual(ayu_week_shifts[first_week], 2)
        self.assertEqual(ayu_week_shifts[second_week], 1)

    def test_date_range_excludes_sales_and_shifts_outside_selected_dates(self):
        selected_day = date(2026, 1, 3)
        following_day = date(2026, 1, 4)
        week_end = date(2026, 1, 9)
        sales = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": week_end,
                    "Tanggal": selected_day,
                    "SPG_Key": "ayu",
                    "Jumlah_Bungkus": 40,
                    "Omset_Rp": 400_000,
                    "Nama_Konsumen": "Buyer 1",
                },
                {
                    "Minggu_Akhir": week_end,
                    "Tanggal": following_day,
                    "SPG_Key": "ayu",
                    "Jumlah_Bungkus": 60,
                    "Omset_Rp": 600_000,
                    "Nama_Konsumen": "Buyer 2",
                },
            ]
        )
        scheduled_days = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": week_end,
                    "Tanggal": day,
                    "SPG_Key": "ayu",
                    "Nama_SPG": "Ayu",
                    "Target_SPG": 50,
                }
                for day in [selected_day, following_day]
            ]
        )

        ranking, weekly_shifts = reportspg._build_spg_date_range_leaderboard(
            sales,
            scheduled_days,
            selected_day,
            selected_day,
        )

        ayu = ranking.iloc[0]
        self.assertEqual(ayu["Hari_Berjadwal"], 1)
        self.assertEqual(ayu["Omset_Bungkus"], 40)
        self.assertEqual(ayu["Konsumen_Beli"], 1)
        self.assertEqual(weekly_shifts.iloc[0]["Jumlah_Shift"], 1)

    def test_empty_schedule_returns_empty_ranking_for_selected_spg(self):
        workday = date(2026, 1, 3)
        scheduled_days = pd.DataFrame(
            columns=[
                "Minggu_Akhir",
                "Tanggal",
                "SPG_Key",
                "Nama_SPG",
                "Target_SPG",
            ]
        )

        ranking, weekly_shifts = reportspg._build_spg_date_range_leaderboard(
            pd.DataFrame(),
            scheduled_days,
            workday,
            workday,
            selected_spg_keys={"ayu"},
        )

        self.assertTrue(ranking.empty)
        self.assertTrue(weekly_shifts.empty)

    def test_period_totals_use_filtered_sales_and_scheduled_spg_targets(self):
        first_day = date(2026, 1, 3)
        next_day = date(2026, 1, 4)
        week_end = date(2026, 1, 9)
        sales = pd.DataFrame(
            [
                {
                    "Tanggal": first_day,
                    "SPG_Key": "ayu",
                    "Jumlah_Bungkus": 30,
                    "Omset_Rp": 300_000,
                    "Nama_Konsumen": "Buyer 1",
                },
                {
                    "Tanggal": next_day,
                    "SPG_Key": "ayu",
                    "Jumlah_Bungkus": 20,
                    "Omset_Rp": 200_000,
                    "Nama_Konsumen": "Buyer 2",
                },
            ]
        )
        scheduled_days = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": week_end,
                    "Tanggal": first_day,
                    "SPG_Key": "ayu",
                    "Nama_SPG": "Ayu",
                    "Target_SPG": 25,
                }
            ]
        )

        ranking, _ = reportspg._build_spg_date_range_leaderboard(
            sales,
            scheduled_days,
            first_day,
            next_day,
        )

        ayu = ranking.iloc[0]
        self.assertEqual(ayu["Target_SPG"], 25)
        self.assertEqual(ayu["Omset_Bungkus"], 50)
        self.assertEqual(ayu["Omset_Rp"], 500_000)
        self.assertEqual(ayu["Konsumen_Beli"], 2)
        self.assertEqual(ayu["Pencapaian_Target_Persen"], 200)

    def test_selected_spg_filter_limits_leaderboard_rows_and_totals(self):
        workday = date(2026, 1, 3)
        week_end = date(2026, 1, 9)
        sales = pd.DataFrame(
            [
                {
                    "Tanggal": workday,
                    "SPG_Key": "ayu",
                    "Jumlah_Bungkus": 30,
                    "Omset_Rp": 300_000,
                    "Nama_Konsumen": "Buyer Ayu",
                },
                {
                    "Tanggal": workday,
                    "SPG_Key": "bela",
                    "Jumlah_Bungkus": 40,
                    "Omset_Rp": 400_000,
                    "Nama_Konsumen": "Buyer Bela",
                },
            ]
        )
        scheduled_days = pd.DataFrame(
            [
                {
                    "Minggu_Akhir": week_end,
                    "Tanggal": workday,
                    "SPG_Key": spg_key,
                    "Nama_SPG": name,
                    "Target_SPG": 25,
                }
                for spg_key, name in [("ayu", "Ayu"), ("bela", "Bela")]
            ]
        )

        ranking, _ = reportspg._build_spg_date_range_leaderboard(
            sales,
            scheduled_days,
            workday,
            workday,
            selected_spg_keys={"ayu"},
        )

        self.assertEqual(ranking["Nama_SPG"].tolist(), ["Ayu"])
        self.assertEqual(ranking.iloc[0]["Omset_Rp"], 300_000)

    def test_leaderboard_uses_spg_target_instead_of_team_target(self):
        workday = date(2026, 1, 3)
        week_end = date(2026, 1, 9)
        details = {
            "2026-01-03 00:00:00|surabaya|a": {
                "tanggal": "2026-01-03",
                "spg_1": "Dewi",
                "brands": ["D.76 Apel", "D.76 Apel Royal"],
            }
        }

        def target_rule_for_brand(brand):
            target_spg, target_team = (
                (30, 60) if brand == "D.76 Apel" else (40, 80)
            )
            return {
                "target_spg": target_spg,
                "target_team": target_team,
                "group": "D_76_Apel",
            }

        with (
            patch.object(reportspg, "load_details", return_value=details),
            patch.object(
                reportspg,
                "get_brand_target_rule",
                side_effect=target_rule_for_brand,
            ),
            patch.object(
                reportspg,
                "get_group_target",
                return_value=40,
            ),
        ):
            scheduled_days, _ = reportspg._get_spg_schedule_data()

        sales = pd.DataFrame(
            [
                {
                    "Tanggal": workday,
                    "Minggu_Akhir": week_end,
                    "SPG_Key": "dewi",
                    "Nama_SPG": "Dewi",
                    "Brand_Rokok": "D.76 Apel",
                    "Jumlah_Bungkus": 55,
                    "Omset_Rp": 300_000,
                    "Nama_Konsumen": "Buyer A",
                }
            ]
        )
        ranking, _ = reportspg._build_spg_date_range_leaderboard(
            sales,
            scheduled_days,
            workday,
            workday,
        )

        self.assertEqual(scheduled_days.iloc[0]["Target_SPG"], 70)
        self.assertEqual(
            scheduled_days.iloc[0]["Target_Per_Brand"],
            {"d.76apel": 30, "d.76apelroyal": 40},
        )
        self.assertAlmostEqual(
            ranking.iloc[0]["Pencapaian_Target_Persen"], 183.33, places=2
        )

    def test_shift_count_deduplicates_same_spg_and_date_across_sectors(self):
        details = {
            "2026-01-03 00:00:00|surabaya|a": {
                "tanggal": "2026-01-03",
                "spg_1": "Ayu",
                "brands": ["Brand A"],
            },
            "2026-01-03 00:00:00|surabaya|b": {
                "tanggal": "2026-01-03",
                "spg_1": "Ayu",
                "brands": ["Brand B"],
            },
            "2026-01-06 00:00:00|surabaya|c": {
                "tanggal": "2026-01-06",
                "spg_1": "Ayu",
                "brands": ["Brand C"],
            },
        }

        with (
            patch.object(reportspg, "load_details", return_value=details),
            patch.object(reportspg, "get_target_for_brand", return_value=25),
        ):
            scheduled_days, shifts = reportspg._get_spg_schedule_data()

        self.assertEqual(len(shifts), 1)
        self.assertEqual(shifts.iloc[0]["Jumlah_Shift"], 2)
        first_day_target = scheduled_days.loc[
            scheduled_days["Tanggal"] == date(2026, 1, 3), "Target_SPG"
        ].iloc[0]
        self.assertEqual(first_day_target, 50)


if __name__ == "__main__":
    unittest.main()
