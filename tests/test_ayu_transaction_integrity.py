import tempfile
import unittest
from pathlib import Path
from ayu_transaction_integrity import TransactionJournal

class TransactionJournalTests(unittest.TestCase):
    def test_stage_and_recover_pending(self):
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d)/'tx.sqlite')
            a = TransactionJournal(path)
            item = a.stage('spg_sale', {'Waktu':'2026-12-19 10:00:00 (WIB)', 'Nama_Konsumen':'A'})
            b = TransactionJournal(path)
            self.assertEqual(len(b.pending_local()),1)
            b.mark_local(item['Transaction_ID'])
            self.assertEqual(b.pending_local(),[])
            self.assertEqual(len(b.pending_remote()),1)
            b.mark_remote(item['Transaction_ID'])
            self.assertEqual(b.pending_remote(),[])
    def test_same_fields_different_transaction_ids(self):
        with tempfile.TemporaryDirectory() as d:
            j=TransactionJournal(str(Path(d)/'tx.sqlite'))
            a=j.stage('spg_sale', {'Nama_Konsumen':'A'})
            b=j.stage('spg_sale', {'Nama_Konsumen':'A'})
            self.assertNotEqual(a['Transaction_ID'],b['Transaction_ID'])
            self.assertEqual(len(j.pending_remote()),2)
    def test_retry_same_id_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            j=TransactionJournal(str(Path(d)/'tx.sqlite'))
            a=j.stage('supervisor_report', {'Jumlah_Kontak_Manual':4})
            self.assertEqual(j.stage('supervisor_report',a),a)
            self.assertEqual(len(j.pending_remote()),1)
    def test_reject_id_reuse_with_different_payload(self):
        with tempfile.TemporaryDirectory() as d:
            j=TransactionJournal(str(Path(d)/'tx.sqlite'))
            a=j.stage('spg_sale', {'Nama_Konsumen':'A'})
            with self.assertRaises(ValueError):
                j.stage('spg_sale', {'Transaction_ID':a['Transaction_ID'],'Nama_Konsumen':'B'})

if __name__=='__main__': unittest.main()
