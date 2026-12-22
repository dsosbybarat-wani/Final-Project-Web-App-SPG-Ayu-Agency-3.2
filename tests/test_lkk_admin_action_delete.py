import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import pandas as pd
from openpyxl import load_workbook

import reportspg


class LkkAdminActionDeleteTests(unittest.TestCase):
    def test_deleting_lock_history_clears_only_matching_active_lock(self):
        first = {
            "team": "Team A",
            "tanggal": "2026-12-22",
            "locked_at": "22-12-2026 10:00",
            "kota": "Surabaya",
            "kecamatan": "Sukomanunggal",
            "warkop": "Giras 73",
            "lkk_id": "point-a",
        }
        other = {
            "team": "Team B",
            "tanggal": "2026-12-22",
            "locked_at": "22-12-2026 10:01",
            "kota": "Surabaya",
            "kecamatan": "Sukomanunggal",
            "warkop": "Giras 73",
            "lkk_id": "point-a",
        }
        with TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "locks.json"
            path.write_text(
                json.dumps({
                    "_riwayat_lock_titik_supervisi": [first, other],
                    "team a": first,
                    "team b": other,
                }),
                encoding="utf-8",
            )
            with patch("reportspg.LOCKED_LKK_POINT_FILE", str(path)):
                removed = reportspg.delete_locked_lkk_history_entry(0, first)

            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(removed, first)
            self.assertEqual(saved["_riwayat_lock_titik_supervisi"], [other])
            self.assertNotIn("team a", saved)
            self.assertEqual(saved["team b"], other)

    def test_lock_delete_rejects_stale_selection_without_writing(self):
        actual = {
            "team": "Team A",
            "tanggal": "2026-12-22",
            "locked_at": "22-12-2026 10:00",
            "kota": "Surabaya",
            "kecamatan": "Sukomanunggal",
            "warkop": "Giras 73",
            "lkk_id": "point-a",
        }
        with TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "locks.json"
            original = json.dumps({"_riwayat_lock_titik_supervisi": [actual]})
            path.write_text(original, encoding="utf-8")
            stale = {**actual, "warkop": "Other point"}
            with patch("reportspg.LOCKED_LKK_POINT_FILE", str(path)):
                with self.assertRaisesRegex(RuntimeError, "berubah"):
                    reportspg.delete_locked_lkk_history_entry(0, stale)
            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_removing_new_lkk_clears_all_locks_with_that_point_id(self):
        matching = {
            "team": "Team A",
            "tanggal": "2026-12-22",
            "locked_at": "22-12-2026 10:00",
            "kota": "Surabaya",
            "kecamatan": "Sukomanunggal",
            "warkop": "Giras 73",
            "lkk_id": "point-a",
        }
        unrelated = {**matching, "team": "Team B", "lkk_id": "point-b"}
        with TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "locks.json"
            path.write_text(
                json.dumps({
                    "_riwayat_lock_titik_supervisi": [matching, unrelated],
                    "team a": matching,
                    "team b": unrelated,
                }),
                encoding="utf-8",
            )
            with patch("reportspg.LOCKED_LKK_POINT_FILE", str(path)):
                removed = reportspg.remove_locked_lkk_points_by_id("point-a")

            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(removed, 2)
            self.assertEqual(saved["_riwayat_lock_titik_supervisi"], [unrelated])
            self.assertNotIn("team a", saved)
            self.assertEqual(saved["team b"], unrelated)

    def test_delete_report_rpc_uses_server_service_role_key(self):
        response = MagicMock()
        response.json.return_value = {"deleted": True}
        with (
            patch("reportspg.st.session_state", {"admin_logged_in": True}),
            patch(
                "reportspg.get_supabase_config",
                return_value=("https://example.supabase.co", "service-secret"),
            ),
            patch("reportspg.requests.post", return_value=response) as post,
        ):
            result = reportspg._lkk_admin_delete_supervisor_action("report-id")

        self.assertTrue(result["deleted"])
        self.assertEqual(
            post.call_args.args[0],
            "https://example.supabase.co/rest/v1/rpc/"
            "lkk_admin_delete_supervisor_action_atomic",
        )
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"],
            "Bearer service-secret",
        )
        self.assertEqual(post.call_args.kwargs["json"], {"p_report_id": "report-id"})

    def test_applied_correction_delete_requires_latest_report_first(self):
        report = {"id": "older-report", "lkk_id": "point-a"}
        history = [{
            "lkk_id": "point-a",
            "application_status": "APPLIED",
        }]
        with patch(
            "reportspg._lkk_validation_request",
            return_value=[{"report_id": "newer-report"}],
        ):
            blocker = reportspg._lkk_delete_report_blocker(report, history)

        self.assertIn("lebih baru", blocker)

    def test_applied_correction_delete_is_blocked_if_latest_cannot_be_read(self):
        report = {"id": "report-a", "lkk_id": "point-a"}
        history = [{
            "lkk_id": "point-a",
            "application_status": "APPLIED",
        }]
        with patch("reportspg._lkk_validation_request", return_value=[]):
            blocker = reportspg._lkk_delete_report_blocker(report, history)

        self.assertIn("tidak dapat diverifikasi", blocker)

    def test_latest_applied_correction_can_be_deleted(self):
        report = {"id": "latest-report", "lkk_id": "point-a"}
        history = [{
            "lkk_id": "point-a",
            "application_status": "APPLIED",
        }]
        with patch(
            "reportspg._lkk_validation_request",
            return_value=[{"report_id": "latest-report"}],
        ):
            blocker = reportspg._lkk_delete_report_blocker(report, history)

        self.assertEqual(blocker, "")

    def test_deleting_applied_correction_restores_matching_master_coordinates(self):
        city, district, name = "Surabaya", "Sukomanunggal", "Giras 73"
        report = {
            "id": "latest-report",
            "lkk_id": reportspg._lkk_master_key(city, district, name),
            "issue_type": "WRONG_COORDINATE",
        }
        history = [{
            "lkk_id": report["lkk_id"],
            "old_latitude": -7.272327,
            "old_longitude": 112.705568,
            "new_latitude": -7.270000,
            "new_longitude": 112.700000,
            "application_status": "APPLIED",
            "applied_at": "2026-12-22T10:00:00+00:00",
        }]
        master = pd.DataFrame([{
            "Kota": city,
            "Kecamatan": district,
            "Nama Warkop / LKK": name,
            "Latitude": -7.270000,
            "Longitude": 112.700000,
        }])

        with TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "master.xlsx"
            path.write_bytes(b"previous-master")
            with (
                patch("reportspg.MASTER_LOKASI_FILE", str(path)),
                patch("reportspg.load_master_lokasi_excel", return_value=master),
                patch("reportspg.location_master_for_storage", side_effect=lambda frame: frame),
            ):
                new_contents, original_contents = (
                    reportspg._lkk_prepare_master_changes_for_report_deletion(
                        report, history
                    )
                )

        self.assertEqual(original_contents[str(path)], b"previous-master")
        restored = load_workbook(io.BytesIO(new_contents[str(path)]), data_only=True)
        row = list(restored["Data LKK Rapih"].iter_rows(values_only=True))[1]
        self.assertEqual(row[3], -7.272327)
        self.assertEqual(row[4], 112.705568)

    def test_deleting_applied_correction_preserves_unrelated_master_edit(self):
        city, district, name = "Surabaya", "Sukomanunggal", "Giras 73"
        report = {
            "id": "latest-report",
            "lkk_id": reportspg._lkk_master_key(city, district, name),
            "issue_type": "WRONG_COORDINATE",
        }
        history = [{
            "lkk_id": report["lkk_id"],
            "old_latitude": -7.272327,
            "old_longitude": 112.705568,
            "new_latitude": -7.270000,
            "new_longitude": 112.700000,
            "application_status": "APPLIED",
        }]
        master = pd.DataFrame([{
            "Kota": city,
            "Kecamatan": district,
            "Nama Warkop / LKK": name,
            "Latitude": -7.275000,
            "Longitude": 112.710000,
        }])

        with (
            patch("reportspg.load_master_lokasi_excel", return_value=master),
            patch("reportspg.location_master_for_storage") as storage,
        ):
            new_contents, original_contents = (
                reportspg._lkk_prepare_master_changes_for_report_deletion(
                    report, history
                )
            )

        self.assertEqual(new_contents, {})
        self.assertEqual(original_contents, {})
        storage.assert_not_called()

    def test_delete_migration_is_atomic_and_service_role_only(self):
        migration = (
            Path(__file__).resolve().parents[1]
            / "supabase/migrations/202612220001_lkk_admin_delete_supervisor_action.sql"
        ).read_text(encoding="utf-8").lower()

        delete_history = migration.index("delete from public.lkk_coordinate_history")
        delete_reviews = migration.index("delete from public.lkk_validation_reviews")
        delete_reports = migration.index("delete from public.lkk_validation_reports")
        delete_points = migration.index("delete from public.lkk_operational_points")
        self.assertLess(delete_history, delete_reviews)
        self.assertLess(delete_reviews, delete_reports)
        self.assertLess(delete_reports, delete_points)
        self.assertIn("security definer", migration)
        self.assertIn("from public, anon, authenticated", migration)
        self.assertIn("to service_role", migration)
        self.assertIn("a newer applied correction exists", migration)


if __name__ == "__main__":
    unittest.main()
