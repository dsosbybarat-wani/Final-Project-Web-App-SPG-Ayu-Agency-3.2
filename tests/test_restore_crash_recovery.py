import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import restore_crash_recovery as recovery


class RestoreCrashRecoveryTests(unittest.TestCase):
    def test_multi_file_failure_rolls_back_prior_replacements(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.json"
            second = Path(directory) / "second.json"
            journal = Path(directory) / "journal.json"
            first.write_bytes(b"old first")
            second.write_bytes(b"old second")
            real_atomic = recovery._atomic
            failed = False

            def fail_once(path, content):
                nonlocal failed
                if Path(path) == second and content == b"new second" and not failed:
                    failed = True
                    raise OSError("simulated write failure")
                real_atomic(path, content)

            with patch.object(recovery, "JOURNAL", journal), patch.object(
                recovery, "_atomic", side_effect=fail_once
            ):
                with self.assertRaisesRegex(OSError, "simulated write failure"):
                    recovery.restore_files_durable({
                        first: b"new first",
                        second: b"new second",
                    })

            self.assertEqual(first.read_bytes(), b"old first")
            self.assertEqual(second.read_bytes(), b"old second")
            self.assertEqual(json.loads(journal.read_text())["status"], "rolled_back")

    def test_durable_restore_can_delete_and_recover_a_file(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "obsolete.geojson"
            journal = Path(directory) / "journal.json"
            target.write_bytes(b"old")

            with patch.object(recovery, "JOURNAL", journal):
                recovery.restore_files_durable({target: None})
                self.assertFalse(target.exists())

                journal.write_text(json.dumps({
                    "id": "test",
                    "status": "prepared",
                    "old": {str(target.resolve()): "bmV3"},
                }))
                self.assertEqual(recovery.recover_pending_restores()["recovered"], 1)

            self.assertEqual(target.read_bytes(), b"new")


if __name__ == "__main__":
    unittest.main()
