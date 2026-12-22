import tempfile
import unittest
from pathlib import Path
from ayu_integrity_phase1 import DurableOutbox, PairedScheduleStore


class IntegrityTests(unittest.TestCase):
    def test_outbox_deduplicates_ids(self):
        with tempfile.TemporaryDirectory() as d:
            out = DurableOutbox(Path(d) / 'queue.db')
            out.enqueue('spg_sale', {'qty': 2}, 'tx-1')
            out.enqueue('spg_sale', {'qty': 2}, 'tx-1')
            self.assertEqual(len(out.pending()), 1)
            seen = set()
            out.replay(lambda eid, kind, payload: seen.add(eid))
            self.assertEqual(len(out.pending()), 0)
            self.assertEqual(seen, {'tx-1'})

    def test_failed_delivery_keeps_pending(self):
        with tempfile.TemporaryDirectory() as d:
            out = DurableOutbox(Path(d) / 'queue.db')
            out.enqueue('spg_sale', {'qty': 1}, 'tx-2')
            with self.assertRaises(RuntimeError):
                out.replay(lambda *args: (_ for _ in ()).throw(RuntimeError('offline')))
            self.assertEqual(len(DurableOutbox(Path(d) / 'queue.db').pending()), 1)

    def test_schedule_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            a, b = root / 'schedule.xlsx', root / 'details.json'
            store = PairedScheduleStore(root / 'journal.json')
            store.replace({a: b'excel', b: b'json'})
            self.assertEqual((a.read_bytes(), b.read_bytes()), (b'excel', b'json'))
            self.assertFalse(store.recover())

if __name__ == '__main__':
    unittest.main()
