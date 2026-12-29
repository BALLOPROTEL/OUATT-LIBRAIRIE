"""Restauration J03-C: pas de destruction, cohérence, et protection anti-écrasement."""
from __future__ import annotations

import sqlite3
from contextlib import closing
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from ops.backup_cli import BackupError, snapshot, verify, restore_copy, integrity_check
from poc_server import init_db


class BackupRestoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "live" / "source.db"
        init_db(self.db)
        self.out = self.root / "backups"

    def test_backup_manifest_and_schema(self):
        dest, manifest = snapshot(self.db, self.out)
        self.assertTrue(dest.exists())
        self.assertTrue(manifest.exists())
        self.assertEqual(verify(dest)["sqlite_user_version"], 6)

    def test_restored_copy_preserves_catalog_and_does_not_touch_source(self):
        with closing(sqlite3.connect(self.db)) as c, c:
            before = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        archive, _ = snapshot(self.db, self.out)
        restored = self.root / "restore" / "test.db"
        restore_copy(archive, restored)
        with closing(sqlite3.connect(restored)) as c, c:
            after = c.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        self.assertEqual(before, after)
        self.assertEqual(integrity_check(restored)[0], 6)
        with self.assertRaises(FileExistsError):
            restore_copy(archive, restored)

    def test_tampering_is_rejected(self):
        archive, _ = snapshot(self.db, self.out)
        with archive.open("ab") as f:
            f.write(b"tamper")
        with self.assertRaises(BackupError):
            verify(archive)
        with self.assertRaises(BackupError):
            restore_copy(archive, self.root / "restore" / "stolen.db")

    def test_refuse_backup_into_live_directory(self):
        with self.assertRaises(BackupError):
            snapshot(self.db, self.db.parent)

    def test_refuse_missing_source(self):
        with self.assertRaises(BackupError):
            snapshot(self.root / "missing.db", self.out)

    def test_no_overwrite_ever(self):
        archive, _ = snapshot(self.db, self.out)
        with self.assertRaises(FileExistsError):
            restore_copy(archive, self.db)


if __name__ == "__main__":
    unittest.main()