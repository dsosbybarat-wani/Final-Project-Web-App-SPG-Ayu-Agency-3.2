"""Ayu Agency Phase 1 primitives. Not wired to the live application.
SQLite durable outbox and crash-recoverable paired file replacement.
"""
import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str)


class DurableOutbox:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL DEFAULT "pending")')

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=30)
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def enqueue(self, kind, payload, event_id=None):
        if not isinstance(payload, dict):
            raise TypeError('payload must be a dict')
        event_id = event_id or str(uuid.uuid4())
        with self._db() as db:
            db.execute('INSERT OR IGNORE INTO outbox(id,kind,payload) VALUES (?,?,?)', (event_id, kind, canonical(payload)))
        return event_id

    def pending(self):
        with self._db() as db:
            return [(row[0], row[1], json.loads(row[2])) for row in db.execute('SELECT id,kind,payload FROM outbox WHERE state="pending" ORDER BY rowid')]

    def acknowledge(self, event_id):
        with self._db() as db:
            db.execute('UPDATE outbox SET state="sent" WHERE id=?', (event_id,))

    def replay(self, apply):
        """Apply must be idempotent on event ID in the destination; acknowledge only on success."""
        count = 0
        for event_id, kind, payload in self.pending():
            apply(event_id, kind, payload)
            self.acknowledge(event_id)
            count += 1
        return count


def _atomic_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=str(path.parent), prefix='.ayu-stage-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
        dir_fd = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        if os.path.exists(name):
            os.unlink(name)


class PairedScheduleStore:
    """Crash recovery by roll-forward; call recover() before reading either file.
    Only one writer per application instance. External writers require a shared lock.
    """
    def __init__(self, journal):
        self.journal = Path(journal)
        self._lock = threading.RLock()

    def recover(self):
        with self._lock:
            if not self.journal.exists():
                return False
            record = json.loads(self.journal.read_text(encoding='utf-8'))
            for item in record['files']:
                data = bytes.fromhex(item['hex'])
                if hashlib.sha256(data).hexdigest() != item['sha256']:
                    raise ValueError('Journal checksum mismatch')
                _atomic_bytes(item['path'], data)
            self.journal.unlink()
            return True

    def replace(self, file_bytes):
        if len(file_bytes) != 2 or any(not isinstance(data, bytes) for data in file_bytes.values()):
            raise ValueError('Exactly two paths with byte contents required')
        with self._lock:
            self.recover()
            files = [{'path': str(Path(path).resolve()), 'hex': data.hex(), 'sha256': hashlib.sha256(data).hexdigest()} for path, data in file_bytes.items()]
            _atomic_bytes(self.journal, canonical({'files': files}).encode('utf-8'))
            self.recover()
