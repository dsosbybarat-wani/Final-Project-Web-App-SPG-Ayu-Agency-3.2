import unittest
from unittest.mock import Mock, patch

import event_mode


class EventBackupTests(unittest.TestCase):
    @patch("event_mode.requests.post")
    @patch("event_mode.load_event_store", return_value={"version": 1, "events": []})
    @patch(
        "event_mode._supabase_event_config",
        return_value=("https://test.supabase.co", "key"),
    )
    def test_automatic_event_backup_reuses_row_and_manual_backup_keeps_history(
        self, _mock_config, _mock_store, mock_post
    ):
        mock_post.return_value = Mock()
        with patch.object(event_mode, "_LAST_EVENT_AUTO_BACKUP_FINGERPRINT", None):
            event_mode.backup_event_store_to_supabase(rolling=True)
            event_mode.backup_event_store_to_supabase(rolling=True)
            event_mode.backup_event_store_to_supabase(rolling=False)

        self.assertEqual(mock_post.call_count, 2)
        automatic_request = mock_post.call_args_list[0].kwargs
        self.assertEqual(
            automatic_request["params"], {"on_conflict": "backup_key"}
        )
        self.assertEqual(
            automatic_request["json"]["backup_key"], "automatic_current"
        )

        manual_request = mock_post.call_args_list[1].kwargs
        self.assertNotIn("params", manual_request)
        self.assertNotIn("backup_key", manual_request["json"])
