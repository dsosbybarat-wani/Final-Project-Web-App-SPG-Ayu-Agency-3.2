import tempfile
import unittest
from pathlib import Path
from ayu_transaction_integrity import TransactionJournal

class StagingRecovery(unittest.TestCase):
    def test_restart_and_retry(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'journal.sqlite3'
            first = TransactionJournal(path)
            sale = first.stage('spg_sale', {'Nama_SPG': 'TEST', 'Jumlah_Bungkus': 2})
            first.mark_local(sale['Transaction_ID'])
            del first
            restarted = TransactionJournal(path)
            self.assertEqual(len(restarted.pending_remote()), 1)
            self.assertEqual(restarted.stage('spg_sale', sale)['Transaction_ID'], sale['Transaction_ID'])
            restarted.mark_remote(sale['Transaction_ID'])
            self.assertEqual(restarted.pending_remote(), [])
    def test_offline_supervisor_pending(self):
        with tempfile.TemporaryDirectory() as d:
            journal = TransactionJournal(Path(d) / 'journal.sqlite3')
            item = journal.stage('supervisor_report', {'Jumlah_Kontak_Manual': 7})
            journal.mark_local(item['Transaction_ID'])
            self.assertEqual(len(TransactionJournal(journal.filename).pending_remote()), 1)
if __name__ == '__main__':
    unittest.main()
