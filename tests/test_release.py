import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from api import app
from database.history import connection, database_path
from manage import copy_database


class ReleaseTests(unittest.TestCase):
    def test_storage_readiness(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(os.environ, {"IMPIREX_DATA_DIR":temp}):
                self.assertEqual(TestClient(app).get("/ready").status_code,200)
                with connection() as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0],0)
            with patch.dict(os.environ, {"IMPIREX_DATA_DIR":str(Path(temp)/"missing")}):
                self.assertEqual(TestClient(app).get("/ready").status_code,503)

    def test_restore_drops_sessions_and_invites_only_from_copy(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"IMPIREX_DATA_DIR":temp}):
            with connection() as db:
                db.execute("INSERT INTO invites VALUES('unused',999999)")
                db.execute("INSERT INTO sessions VALUES('previous',1,999999)")
            snapshot = Path(temp)/"backup.db"
            recovery = Path(temp)/"restored.db"
            copy_database(database_path(), snapshot)
            copy_database(snapshot, recovery, restore=True)
            for path,expected in [(snapshot,1),(database_path(),1),(recovery,0)]:
                with sqlite3.connect(path) as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM invites").fetchone()[0],expected)
                    self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone()[0],expected)
