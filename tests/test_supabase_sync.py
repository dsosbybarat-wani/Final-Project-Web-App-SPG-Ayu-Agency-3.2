import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import requests

import reportspg
from reportspg import (
    enqueue_supabase_entry,
    flush_supabase_entry_queue,
    pending_supabase_entry_count,
    replay_supabase_entries_into_local,
)


class SupabaseEntrySyncTests(unittest.TestCase):
    def test_enqueue_stores_new_entry_with_unique_id(self):
        with TemporaryDirectory() as temporary_directory:
            queue_path = str(Path(temporary_directory) / "queue.json")

            first_id = enqueue_supabase_entry(
                "spg_sale", {"Nama_Konsumen": "A"}, queue_path=queue_path
            )
            second_id = enqueue_supabase_entry(
                "supervisor_report", {"Warkop_LKK": "B"}, queue_path=queue_path
            )

            queue = json.loads(Path(queue_path).read_text(encoding="utf-8"))
            self.assertNotEqual(first_id, second_id)
            self.assertEqual(pending_supabase_entry_count(queue_path), 2)
            self.assertEqual([entry["id"] for entry in queue], [first_id, second_id])

    @patch(
        "reportspg.get_supabase_config",
        return_value=("https://example.supabase.co", "secret"),
    )
    @patch("reportspg.requests.post")
    def test_failed_delivery_keeps_entry_queued_and_retry_deduplicates(
        self, post, _get_supabase_config
    ):
        with TemporaryDirectory() as temporary_directory:
            queue_path = str(Path(temporary_directory) / "queue.json")
            entry_id = enqueue_supabase_entry(
                "spg_sale", {"Nama_Konsumen": "A"}, queue_path=queue_path
            )
            post.side_effect = requests.ConnectionError("offline")

            with self.assertRaises(RuntimeError):
                flush_supabase_entry_queue(queue_path=queue_path)
            self.assertEqual(pending_supabase_entry_count(queue_path), 1)

            response = MagicMock()
            response.raise_for_status.return_value = None
            post.side_effect = None
            post.return_value = response
            self.assertEqual(flush_supabase_entry_queue(queue_path=queue_path), 1)

            self.assertEqual(pending_supabase_entry_count(queue_path), 0)
            self.assertEqual(post.call_args.kwargs["json"][0]["id"], entry_id)
            self.assertEqual(
                post.call_args.args[0],
                "https://example.supabase.co/rest/v1/app_entries",
            )
            self.assertEqual(
                post.call_args.kwargs["headers"]["Prefer"],
                "resolution=ignore-duplicates,return=minimal",
            )

    def test_enqueue_supports_mutations_with_stable_record_identity(self):
        with TemporaryDirectory() as temporary_directory:
            queue_path = str(Path(temporary_directory) / "queue.json")
            before = {"Waktu": "2026-12-17 10:00:00", "Nama_Konsumen": "A"}
            entry_id = enqueue_supabase_entry(
                "spg_sale",
                {"Waktu": "2026-12-17 10:00:00", "Nama_Konsumen": "A"},
                queue_path=queue_path,
                operation="delete",
                previous_data=before,
            )

            entry = json.loads(Path(queue_path).read_text(encoding="utf-8"))[0]
            self.assertEqual(entry["id"], entry_id)
            self.assertEqual(entry["operation"], "delete")
            self.assertEqual(entry["previous_data"], before)
            self.assertEqual(len(entry["record_id"]), 64)

    @patch("reportspg.get_supabase_config", return_value=("https://example.supabase.co", "secret"))
    @patch("reportspg.requests.get")
    def test_replay_applies_insert_update_delete_idempotently(
        self, get, _get_supabase_config
    ):
        with TemporaryDirectory() as temporary_directory:
            sales_path = Path(temporary_directory) / "sales.csv"
            supervisor_path = Path(temporary_directory) / "supervisor.csv"
            journal_path = Path(temporary_directory) / "restore.json"
            first = {column: "" for column in reportspg.EXPECTED_COLUMNS}
            first.update({
                "Waktu": "2026-12-17 10:00:00",
                "Nama_SPG": "Ayu",
                "Warkop_LKK": "Titik A",
                "Brand_Rokok": "Brand",
                "Nama_Konsumen": "Pelanggan A",
                "No_HP": "081",
                "Jumlah_Bungkus": "1",
            })
            removed = {**first, "Nama_Konsumen": "Pelanggan B", "No_HP": "082"}
            import pandas as pd

            pd.DataFrame([first, removed], columns=reportspg.EXPECTED_COLUMNS).to_csv(
                sales_path, index=False
            )
            pd.DataFrame(columns=reportspg.EXPECTED_SUPERVISI_COLUMNS).to_csv(
                supervisor_path, index=False
            )
            updated = {
                **first,
                "Nama_Konsumen": "Pelanggan A Updated",
                "Jumlah_Bungkus": "3",
            }
            events = [
                {
                    "id": "1",
                    "entry_type": "spg_sale",
                    "operation": "update",
                    "record_id": "stable-id",
                    "previous_data": first,
                    "data": updated,
                },
                {
                    "id": "2",
                    "entry_type": "spg_sale",
                    "operation": "delete",
                    "record_id": "delete-id",
                    "previous_data": removed,
                    "data": removed,
                },
            ]
            response = MagicMock()
            response.json.return_value = events
            response.raise_for_status.return_value = None
            get.return_value = response
            overrides = {
                "DB_FILE": str(sales_path),
                "DB_SUPERVISI_KONTAK_FILE": str(supervisor_path),
            }

            with patch.multiple(reportspg, **overrides), patch(
                "restore_crash_recovery.JOURNAL", journal_path
            ):
                replay_supabase_entries_into_local()
                replay_supabase_entries_into_local()

            sales = pd.read_csv(sales_path, dtype=str, keep_default_na=False)
            self.assertEqual(len(sales), 1)
            self.assertEqual(sales.iloc[0]["Nama_Konsumen"], "Pelanggan A Updated")
            self.assertEqual(sales.iloc[0]["Jumlah_Bungkus"], "3")


if __name__ == "__main__":
    unittest.main()
