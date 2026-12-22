AYU AGENCY - INTEGRITY PATCH / STAGING CANDIDATE
Status: OFFLINE TESTED, NOT PRODUCTION APPROVED

Files to place together in an isolated development copy:
- reportspg_integrity_final_staging.py -> rename to reportspg.py ONLY IN STAGING COPY
- ayu_transaction_integrity.py (existing dependency)
- ayu_integrity_phase1.py (existing dependency)
- test_replay_final.py (isolated offline test, not part of app)

Changes:
1. Replay validates UUID and rejects ambiguous identity, unmatched UPDATE/DELETE.
2. Snapshot merge preserves multiplicity of identical legacy rows, comparing full rows.
3. Restore no longer clears pending journal flags before recovery.
4. Auto-restore pauses journal flush if replay failed.
5. Queue UPDATE/DELETE rejects historical rows without valid UUID.

Limitations / BLOCKERS:
- No actual Supabase Testing restore, credentials, live data or MacBook repo were accessed.
- Full application startup and admin edit/delete workflows were NOT tested.
- Historical Transaction_ID='-' rows cannot be safely edited/deleted remotely until a stable migration is designed.
- Snapshot merge with edited versions of the same transaction can retain both; full restore/reconciliation must be validated on a disposable copy.
- Current replay uses created_at >= captured_at; boundary events and concurrent writes need end-to-end verification.
- The journal recovery sequence must be tested against real local files and an isolated database before production.

INSTALL (STAGING ONLY):
1. Checkout development and make a separate working copy; copy all local data + SQLite journal backups.
2. Do not reuse production credentials. Use isolated Supabase Testing credentials only.
3. Copy the staging file as reportspg.py in that copy, preserve original for rollback.
4. Run python -m py_compile reportspg.py
5. Run offline tests and manual UI smoke tests with synthetic records.
6. Before any restore compare counts, Transaction_ID uniqueness, sales totals, historical price snapshots, and journal pending states before/after two replays.
7. If any mismatch, stop; restore staging from untouched safety copy.
