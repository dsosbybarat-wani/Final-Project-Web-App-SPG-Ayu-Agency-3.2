import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import reportspg


class GoogleSheetBackupTests(unittest.TestCase):
    @patch("reportspg.st.cache_data.clear")
    @patch("reportspg.get_latest_supabase_backup")
    @patch("reportspg.restore_supabase_backup")
    def test_startup_restore_uses_snapshot_master_without_merging_repo_names(
        self, mock_restore, mock_latest_backup, _mock_cache_clear
    ):
        snapshot = {
            "backup_version": 1,
            "master_data": {"nama_spg": ["Ayu", "Supabase SPG"]},
        }
        mock_latest_backup.return_value = {"data": snapshot}
        mock_restore.return_value = {
            "mode": "full_replace",
            "files_written": 1,
            "safety_snapshot": "safety.json",
        }

        with tempfile.TemporaryDirectory() as directory:
            flag_path = os.path.join(directory, "restored.flag")
            with patch("reportspg.RESTORE_BOOT_FLAG_FILE", flag_path), patch.dict(
                os.environ, {reportspg._AUTO_RESTORE_ENV_KEY: ""}, clear=False
            ):
                result = reportspg.auto_restore_from_supabase_on_startup()

        self.assertEqual(result["status"], "restored")
        restored_snapshot = mock_restore.call_args.args[0]
        self.assertEqual(
            restored_snapshot["master_data"]["nama_spg"],
            ["Ayu", "Supabase SPG"],
        )
        self.assertEqual(snapshot["master_data"]["nama_spg"], ["Ayu", "Supabase SPG"])
        mock_restore.assert_called_once_with(restored_snapshot)

    def test_snapshot_fingerprint_detects_changes_and_legacy_snapshot_still_loads(self):
        snapshot = reportspg._seal_supabase_snapshot({
            "backup_version": 1,
            "datasets": {"rekap_laporan": [["Waktu"]]},
            "master_data": {},
        })

        self.assertTrue(reportspg.validate_supabase_snapshot(snapshot))
        snapshot["master_data"]["akses_user"] = {"admin": True}
        with self.assertRaisesRegex(RuntimeError, "Fingerprint"):
            reportspg.validate_supabase_snapshot(snapshot)
        self.assertTrue(reportspg.validate_supabase_snapshot({
            "backup_version": 1,
            "datasets": {},
            "master_data": {},
        }))

    @patch("reportspg.requests.post")
    @patch("reportspg.get_supabase_config", return_value=("https://test.supabase.co", "key"))
    def test_automatic_backup_upserts_rolling_row(self, _mock_config, mock_post):
        snapshot = reportspg._seal_supabase_snapshot({
            "backup_version": 1,
            "datasets": {},
            "master_data": {},
        })

        reportspg.post_supabase_backup(snapshot, rolling=True)

        request = mock_post.call_args.kwargs
        self.assertEqual(request["params"], {"on_conflict": "backup_key"})
        self.assertEqual(request["json"]["backup_key"], "automatic_current")
        self.assertIn("created_at", request["json"])
        self.assertIn("resolution=merge-duplicates", request["headers"]["Prefer"])

    @patch("reportspg.requests.post")
    @patch("reportspg.get_supabase_config", return_value=("https://test.supabase.co", "key"))
    def test_manual_backup_keeps_a_separate_history_row(self, _mock_config, mock_post):
        snapshot = reportspg._seal_supabase_snapshot({
            "backup_version": 1,
            "datasets": {},
            "master_data": {},
        })

        reportspg.post_supabase_backup(snapshot)

        request = mock_post.call_args.kwargs
        self.assertNotIn("params", request)
        self.assertNotIn("backup_key", request["json"])
        self.assertEqual(request["headers"]["Prefer"], "return=minimal")

    @patch("reportspg.post_supabase_backup")
    @patch("reportspg._backup_file_signature", return_value="file-signature")
    def test_automatic_backup_skips_unchanged_snapshot_content(
        self, _mock_file_signature, mock_post
    ):
        first_snapshot = reportspg._seal_supabase_snapshot({
            "backup_version": 1,
            "captured_at": "2026-12-22T00:00:00+00:00",
            "datasets": {"rekap_laporan": [["Waktu"], ["2026-12-22"]]},
            "master_data": {},
        })
        second_snapshot = reportspg._seal_supabase_snapshot({
            **first_snapshot,
            "captured_at": "2026-12-23T00:00:00+00:00",
        })

        with patch.dict(
            os.environ,
            {
                reportspg._LAST_BACKUP_SIGNATURE_KEY: "",
                reportspg._LAST_BACKUP_CONTENT_KEY: "",
            },
            clear=False,
        ), patch(
            "reportspg.load_supabase_backup_data",
            side_effect=[first_snapshot, second_snapshot],
        ):
            self.assertTrue(reportspg._post_full_backup(automatic=True))
            self.assertFalse(reportspg._post_full_backup(automatic=True))

        mock_post.assert_called_once_with(first_snapshot, rolling=True)

    def test_restore_modes_select_only_their_dataset_groups(self):
        snapshot = {
            "backup_version": 1,
            "datasets": {
                "rekap_laporan": [["Waktu"]],
                "rekap_supervisi": [["Waktu"]],
                "jadwal_spg": [["Tanggal"]],
                "master_warkop": [["Warkop_LKK"]],
            },
            "master_data": {
                "nama_spg": ["Snapshot SPG"],
                "data_event": {"events": []},
            },
        }

        master = reportspg._snapshot_for_restore_mode(snapshot, "master_replace")
        data = reportspg._snapshot_for_restore_mode(snapshot, "data_replace")

        self.assertEqual(set(master["datasets"]), {"jadwal_spg", "master_warkop"})
        self.assertEqual(master["master_data"], {"nama_spg": ["Snapshot SPG"]})
        self.assertEqual(set(data["datasets"]), {"rekap_laporan", "rekap_supervisi"})
        self.assertEqual(data["master_data"], {"data_event": {"events": []}})

    def test_merge_prefers_snapshot_for_same_event_id_without_dropping_local_events(self):
        merged = reportspg._merge_snapshot_value(
            {
                "version": 1,
                "events": [
                    {"id": "local", "name": "Local"},
                    {"id": "shared", "name": "Old"},
                ],
            },
            {
                "version": 1,
                "events": [
                    {"id": "shared", "name": "Updated"},
                    {"id": "remote", "name": "Remote"},
                ],
            },
        )

        self.assertEqual(
            {event["id"]: event["name"] for event in merged["events"]},
            {"local": "Local", "shared": "Updated", "remote": "Remote"},
        )

    @patch("reportspg.get_google_sheet_backup_token", return_value="secret-token")
    @patch("reportspg.requests.post")
    def test_post_google_sheet_adds_configured_token(self, mock_post, _mock_token):
        response = Mock()
        response.status_code = 200
        response.headers = {"Content-Type": "application/json"}
        response.raise_for_status.return_value = None
        response.json.return_value = {"status": "success"}
        mock_post.return_value = response

        result = reportspg.post_google_sheet({"action": "load"})

        sent_payload = json.loads(mock_post.call_args.kwargs["data"])
        self.assertEqual(sent_payload["token"], "secret-token")
        self.assertEqual(sent_payload["action"], "load")
        self.assertEqual(result, {"status": "success"})

    @patch("reportspg.get_google_sheet_backup_token", return_value="secret-token")
    @patch("reportspg.requests.post")
    def test_successful_http_html_backup_is_reported_as_unverified_warning(
        self, mock_post, _mock_token
    ):
        response = Mock()
        response.status_code = 200
        response.headers = {"Content-Type": "text/html; charset=utf-8"}
        response.url = "https://script.google.com/macros/s/test/exec"
        response.raise_for_status.return_value = None
        response.json.side_effect = ValueError("not JSON")
        mock_post.return_value = response

        with self.assertRaises(reportspg.GoogleSheetBackupUnverifiedError) as error:
            reportspg.post_google_sheet({
                "action": "backup",
                "backup_version": 1,
                "datasets": {},
                "master_data": {},
            })

        self.assertIn("Backup mungkin sudah tersimpan", str(error.exception))
        self.assertIn("HTTP 200", str(error.exception))
        self.assertIn("Periksa isi sheet sebelum mencoba lagi", str(error.exception))
        self.assertNotIn("bukan JSON", str(error.exception))

    def test_backup_preview_includes_masters_and_preserves_missing_sheet_data(self):
        snapshot = {
            "backup_version": 1,
            "datasets": {
                "rekap_laporan": [["col"]],
                "jadwal_spg": [["col"]],
                "master_warkop": [],
            },
            "master_data": {
                "nama_spg": ["SPG A"],
                "nama_team": ["Team A"],
                "team_brand": {},
                "brand_rokok": ["Brand A"],
                "target_brand": {},
                "harga_konsumen": {},
                "plat_kendaraan": [],
                "jadwal_detail": {},
            },
        }

        preview = reportspg._backup_restore_preview("Google Sheet", snapshot)

        self.assertIn("Master nama SPG", preview["Data"].tolist())
        supervisor_action = preview.loc[
            preview["Data"] == "Master nama Supervisi", "Tindakan"
        ].iloc[0]
        self.assertEqual(supervisor_action, "Dipertahankan (tidak ada di Sheet)")
        empty_schedule_action = preview.loc[
            preview["Data"] == "Jadwal SPG", "Tindakan"
        ].iloc[0]
        self.assertEqual(empty_schedule_action, "Akan dikosongkan")
        missing_dataset_action = preview.loc[
            preview["Data"] == "Laporan supervisi", "Tindakan"
        ].iloc[0]
        self.assertEqual(missing_dataset_action, "Dilewati (tidak ada data)")

    def test_backup_response_rejects_old_apps_script_without_tab_confirmation(self):
        with self.assertRaisesRegex(RuntimeError, "deploy ulang Apps Script"):
            reportspg.validate_google_sheet_backup_response({
                "status": "success",
                "message": "Backup selesai.",
            })

    def test_backup_response_requires_every_dataset_and_master_tab(self):
        self.assertEqual(len(reportspg.GOOGLE_SHEET_BACKUP_TABS), 22)
        response = {
            "status": "success",
            "backup_version": 1,
            "updated_sheets": list(reportspg.GOOGLE_SHEET_BACKUP_TABS.values()),
        }

        self.assertIs(
            reportspg.validate_google_sheet_backup_response(response), response
        )
        response["updated_sheets"].remove("Master_Akses_User")
        with self.assertRaisesRegex(RuntimeError, "Master_Akses_User"):
            reportspg.validate_google_sheet_backup_response(response)

    def test_load_response_requires_all_backup_tabs_and_snapshot_data(self):
        snapshot = {
            "backup_version": 1,
            "loaded_sheets": list(reportspg.GOOGLE_SHEET_BACKUP_TABS.values()),
            "datasets": {
                "rekap_laporan": [],
                "rekap_supervisi": [],
                "jadwal_spg": [],
                "master_warkop": [],
            },
            "master_data": {
                "nama_spg": [],
                "nama_supervisi": [],
                "nama_team": {},
                "team_brand": {},
                "brand_rokok": [],
                "target_brand": {},
                "harga_konsumen": {},
                "plat_kendaraan": [],
                "jadwal_detail": {},
                "akses_user": None,
                "status_warkop": None,
                "pengaturan_geotag": None,
            },
        }

        self.assertIs(reportspg.validate_google_sheet_load_response(snapshot), snapshot)
        snapshot["loaded_sheets"].remove("Master_Team_Brand")
        with self.assertRaisesRegex(RuntimeError, "Master_Team_Brand"):
            reportspg.validate_google_sheet_load_response(snapshot)

    @patch("reportspg.load_master_supervisors", return_value=[])
    @patch("reportspg.load_master_spgs", return_value=["Ayu", "Siska"])
    @patch("reportspg._read_json_safe", return_value={})
    @patch("reportspg.os.path.exists", return_value=False)
    def test_backup_snapshot_uses_effective_spg_master_list(
        self, _mock_exists, _mock_json, _mock_spgs, _mock_supervisors
    ):
        with patch(
            "reportspg._read_geojson_snapshot_files",
            return_value={"district.geojson": "{\"type\":\"FeatureCollection\"}"},
        ):
            snapshot = reportspg.load_supabase_backup_data()

        self.assertEqual(snapshot["master_data"]["nama_spg"], ["Ayu", "Siska"])
        self.assertEqual(
            set(snapshot["datasets"]),
            {"rekap_laporan", "rekap_supervisi", "jadwal_spg", "master_warkop"},
        )
        self.assertEqual(snapshot["master_data"]["geojson_files"], {
            "district.geojson": "{\"type\":\"FeatureCollection\"}"
        })
        self.assertTrue(reportspg.validate_supabase_snapshot(snapshot))

    @patch("reportspg.st.cache_data.clear")
    def test_restoring_backup_clears_cached_application_data(self, mock_clear):
        snapshot = {
            "backup_version": 1,
            "datasets": {
                "rekap_laporan": [reportspg.EXPECTED_COLUMNS],
                "rekap_supervisi": [reportspg.EXPECTED_SUPERVISI_COLUMNS],
                "jadwal_spg": [["Kota", "Kecamatan"]],
                "master_warkop": [["Kota", "Kecamatan"]],
            },
            "master_data": {
                "nama_spg": ["Ayu"],
                "nama_supervisi": [],
                "nama_team": {},
                "team_brand": {},
                "brand_rokok": [],
                "target_brand": {},
                "harga_konsumen": {},
                "plat_kendaraan": [],
                "jadwal_detail": {},
            },
        }

        with tempfile.TemporaryDirectory() as directory:
            path_overrides = {
                "DB_FILE": "laporan.csv",
                "DB_SUPERVISI_KONTAK_FILE": "supervisi.csv",
                "JADWAL_SPG_FILE": "jadwal.xlsx",
                "MASTER_LOKASI_FILE": "warkop.xlsx",
                "MASTER_SPG_FILE": "master_spg.json",
                "MASTER_SUPERVISI_FILE": "master_supervisi.json",
                "MASTER_TEAM_NAME_FILE": "master_team.json",
                "MASTER_TEAM_BRAND_FILE": "team_brand.json",
                "MASTER_BRAND_FILE": "brand.json",
                "MASTER_TARGET_FILE": "target.json",
                "MASTER_HARGA_FILE": "harga.json",
                "MASTER_PLAT_FILE": "plat.json",
                "SCHEDULE_DETAIL_FILE": "jadwal_detail.json",
                "RESTORE_SAFETY_SNAPSHOT_FILE": "safety/latest.json",
            }
            with patch.multiple(
                reportspg,
                **{
                    name: os.path.join(directory, filename)
                    for name, filename in path_overrides.items()
                },
            ), patch(
                "integrity.JOURNAL",
                Path(directory) / "restore.json",
            ):
                result = reportspg.restore_supabase_backup(snapshot)
                self.assertTrue(
                    os.path.isfile(os.path.join(directory, "safety", "latest.json"))
                )

        mock_clear.assert_called_once_with()
        self.assertEqual(result["mode"], "full_replace")

    @patch("reportspg.persist_master_spg_names")
    @patch("reportspg.write_json_atomic")
    def test_saving_master_spg_also_persists_schedule_snapshot(
        self, mock_write_json, mock_persist
    ):
        names = ["Ayu", "Siska"]

        reportspg.save_master_spgs(names)

        mock_write_json.assert_called_once_with(reportspg.MASTER_SPG_FILE, names)
        mock_persist.assert_called_once_with(names)

    @patch("reportspg.restore_supabase_backup")
    @patch("reportspg.load_master_supervisors", return_value=["Supervisor A"])
    @patch("reportspg.os.path.exists", return_value=False)
    def test_restore_snapshot_uses_supabase_restore_and_keeps_missing_local_values(
        self, _mock_exists, _mock_supervisors, mock_restore
    ):
        reportspg._restore_google_sheet_data({
            "backup_version": 1,
            "datasets": {"rekap_laporan": [["column"], ["new row"]]},
            "master_data": {"nama_spg": ["New SPG"]},
        })

        restored_snapshot = mock_restore.call_args.args[0]
        self.assertEqual(restored_snapshot["datasets"]["rekap_laporan"], [
            ["column"],
            ["new row"],
        ])
        self.assertIn("jadwal_spg", restored_snapshot["datasets"])
        self.assertEqual(restored_snapshot["master_data"]["nama_spg"], ["New SPG"])
        self.assertEqual(
            restored_snapshot["master_data"]["nama_supervisi"], ["Supervisor A"]
        )
        self.assertIn("jadwal_detail", restored_snapshot["master_data"])


if __name__ == "__main__":
    unittest.main()
