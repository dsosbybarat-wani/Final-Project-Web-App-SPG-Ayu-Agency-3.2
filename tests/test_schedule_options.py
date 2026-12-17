import unittest
from datetime import date, datetime, timezone
from unittest.mock import Mock, call, patch

import schedule_entry
from schedule_entry import brands_for_team, supervisi_choices


class ScheduleOptionTests(unittest.TestCase):
    def test_schedule_date_default_uses_wib_day_near_utc_midnight(self):
        with patch("schedule_entry.datetime") as mocked_datetime:
            mocked_datetime.now.return_value = datetime(
                2026, 12, 10, 23, 30, tzinfo=timezone.utc
            )

            self.assertEqual(schedule_entry._today_wib(), date(2026, 12, 11))

    def test_schedule_week_50_is_december_7_through_11(self):
        week_50_label, week_50_sort = schedule_entry.week_info(date(2026, 12, 7))

        self.assertEqual(
            week_50_label,
            "Minggu ke-50 · 07-12-2026 s.d. 11-12-2026",
        )
        self.assertEqual(week_50_sort, (2026, 50))
        self.assertEqual(
            schedule_entry.week_info(date(2026, 12, 11)),
            (week_50_label, week_50_sort),
        )
        self.assertEqual(schedule_entry.week_info(date(2026, 12, 12))[1], (2026, 51))

    def test_schedule_saves_trigger_backup_after_persistence(self):
        backup_callback = Mock()
        previous_callback = schedule_entry._schedule_backup_callback
        schedule_entry.set_schedule_backup_callback(backup_callback)
        try:
            # Test ini hanya memeriksa pemicu backup, bukan kunci jadwal lampau.
            lock_patch = patch("schedule_entry.past_schedule_changes", return_value=[])
            lock_patch.start()
            self.addCleanup(lock_patch.stop)
            with patch("schedule_entry.write_dataframe_atomic") as write_schedule:
                self.assertTrue(schedule_entry.save_schedule(None))
                write_schedule.assert_called_once()

            with patch("schedule_entry.write_json_atomic") as write_details:
                self.assertTrue(schedule_entry.save_details({}))
                write_details.assert_called_once()
        finally:
            schedule_entry.set_schedule_backup_callback(previous_callback)

        self.assertEqual(
            backup_callback.call_args_list,
            [
                call("Jadwal SPG"),
                call("Detail Jadwal SPG"),
            ],
        )

    def test_brand_choices_follow_team_name(self):
        brands = [
            "Black Matcha K12",
            "Black Matcha Siro",
            "D.Super 12",
            "D.Super Kretek",
            "D.76 Apel",
            "D.76 Apel Royal",
            "Djarum 76 Aksara",
        ]

        with patch(
            "schedule_entry.read_json",
            side_effect=lambda path, fallback: brands if path == "master_brand_rokok.json" else {},
        ):
            matcha = brands_for_team("Team Matcha AA 1")
            super_team = brands_for_team("Team Super AA 1")
            apel_team = brands_for_team("Team Apel Royal AA 1")

        self.assertEqual(matcha, ["Black Matcha K12", "Black Matcha Siro"])
        self.assertEqual(super_team, ["D.Super 12", "D.Super Kretek"])
        self.assertEqual(apel_team, ["D.76 Apel", "D.76 Apel Royal"])

    def test_team_brand_choices_combine_manual_allocation_and_name_match(self):
        brands = ["Fresh Cola 16", "Brand Baru"]
        team_allocations = {"Team Fresh": ["Brand Baru"]}

        with patch(
            "schedule_entry.read_json",
            side_effect=lambda path, fallback: (
                brands
                if path == "master_brand_rokok.json"
                else team_allocations
                if path == "master_team_brand.json"
                else {}
            ),
        ):
            allowed_brands = brands_for_team("Team Fresh")

        self.assertEqual(
            allowed_brands,
            ["Brand Baru", "Fresh Cola 16"],
        )

    def test_custom_team_uses_allocation_saved_under_its_slot(self):
        brands = ["LA Bold 20", "Brand Lain"]
        team_allocations = {"Team SPG 1": ["LA Bold 20"]}
        team_names = {"Team SPG 1": "Team Ibiza"}

        with patch(
            "schedule_entry.team_mapping", return_value=team_names
        ), patch(
            "schedule_entry.read_json",
            side_effect=lambda path, fallback: (
                brands
                if path == "master_brand_rokok.json"
                else team_allocations
                if path == "master_team_brand.json"
                else {}
            ),
        ):
            allowed_brands = brands_for_team("Team Ibiza")

        self.assertEqual(allowed_brands, ["LA Bold 20"])

    def test_event_team_uses_only_brands_selected_in_master_allocation(self):
        brands = ["LA Bold 20", "Brand Baru", "LA Ice 16"]
        team_allocations = {
            "Team Event Ibiza": ["Brand Baru", "LA Ice 16"],
            "Team SPG 1": ["LA Bold 20"],
        }
        team_names = {"Team SPG 1": "Team Event Ibiza"}

        with patch(
            "schedule_entry.read_json",
            side_effect=lambda path, fallback: (
                brands
                if path == "master_brand_rokok.json"
                else team_allocations
                if path == "master_team_brand.json"
                else team_names
                if path == "master_nama_team.json"
                else {}
            ),
        ):
            allowed_brands = brands_for_team("Team Event Ibiza")

        self.assertEqual(allowed_brands, ["Brand Baru", "LA Ice 16"])

    def test_venue_team_without_manual_allocation_has_no_allowed_brands(self):
        brands = ["LA Bold 20", "Brand Baru"]
        with patch(
            "schedule_entry.read_json",
            side_effect=lambda path, fallback: (
                brands if path == "master_brand_rokok.json" else {}
            ),
        ):
            allowed_brands = brands_for_team("Team Venue Shamrock")

        self.assertEqual(allowed_brands, [])

    def test_brand_family_teams_only_get_their_assigned_brands(self):
        brands = [
            "D.Super 12",
            "D.Super Kretek 12",
            "D.76 Apel 12",
            "D.76 Apel Royal 12",
            "Forte Fuji Apple 20",
            "Black Matcha K12",
            "Black Matcha Siro 16",
            "Black Matcha Kuro 16",
            "LA Lights 16",
            "LA Ice 16",
            "LA Ice Purple Boost 16",
            "LA Ice Mangoboost 16",
            "LA Bold 16",
            "LA Bold 20",
            "LA Bold 16 - Venue Shamrock",
            "LA Bold 20 - Venue Shamrock",
            "Brand Baru",
        ]
        allocations = {
            "Team Apel": ["Brand Baru"],
            "Team Super": ["D.76 Apel 12"],
            "Team Matcha": ["Brand Baru"],
            "Team LA Family": ["Brand Baru"],
            "Team Bold": ["Brand Baru"],
            "Team Venue/Event LA Bold - Shamrock": ["LA Bold 16 - Venue Shamrock"],
        }

        with patch(
            "schedule_entry.read_json",
            side_effect=lambda path, fallback: (
                brands
                if path == "master_brand_rokok.json"
                else allocations
                if path == "master_team_brand.json"
                else {}
            ),
        ):
            self.assertEqual(
                brands_for_team("Tim Apel"),
                ["D.76 Apel 12", "D.76 Apel Royal 12"],
            )
            self.assertEqual(
                brands_for_team("Team Super"),
                ["D.Super 12", "D.Super Kretek 12"],
            )
            self.assertEqual(
                brands_for_team("Team Matcha"),
                ["Black Matcha K12", "Black Matcha Siro 16", "Black Matcha Kuro 16"],
            )
            self.assertEqual(
                brands_for_team("Team LA Family"),
                [
                    "LA Lights 16",
                    "LA Ice 16",
                    "LA Ice Purple Boost 16",
                    "LA Ice Mangoboost 16",
                ],
            )
            self.assertEqual(
                brands_for_team("Team Bold"),
                ["LA Bold 16", "LA Bold 20"],
            )
            self.assertEqual(
                brands_for_team("Team Venue/Event LA Bold - Shamrock"),
                ["LA Bold 16 - Venue Shamrock"],
            )

    @patch(
        "schedule_entry.load_master_akses",
        return_value={"supervisi_pins": {"Maya": "1234", "Rina": "5678"}},
    )
    def test_supervisor_choices_include_saved_assignments_and_access_names(self, _load_access):
        details = {
            "assignment-1": {"supervisi": "Rina"},
            "assignment-2": {"supervisi": "Dewi"},
            "assignment-3": {"supervisi": " - "},
        }

        self.assertEqual(supervisi_choices(details), ["Dewi", "Maya", "Rina"])


if __name__ == "__main__":
    unittest.main()
