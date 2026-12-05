import sqlite3
import tempfile
import unittest
from database.policy import issue_invite
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from api import app
from database.accounts import authenticate, register, theme
from database.history import history


class AccountTests(unittest.TestCase):
    def test_private_reports_and_theme(self):
        with tempfile.TemporaryDirectory() as tmp, patch("database.history.ROOT", Path(tmp)):
            (Path(tmp)/"database").mkdir()
            account = register("Reader", "a private passphrase", issue_invite())
            with self.assertRaises(ValueError):
                register("reader", "another passphrase", issue_invite())
            self.assertIsNone(authenticate("reader", "wrong"))
            theme(account[0],True)
            self.assertTrue(authenticate("READER", "a private passphrase")[2])
            register("writer", "second private phrase", issue_invite())
            first = TestClient(app)
            first.auth = ("reader","a private passphrase")
            second = TestClient(app)
            second.auth = ("writer","second private phrase")
            self.assertEqual(TestClient(app).get("/reports").status_code,401)
            url = "/reports/" + str(first.post("/reports",json={}).json()["id"])
            self.assertEqual(second.get("/reports").json(),[])
            self.assertEqual(second.get(url).status_code,404)
            self.assertEqual(second.get(url+"/pdf").status_code,404)
            self.assertEqual(second.post(url+"/questions",json={"question":"Who?"}).status_code,404)

    def test_unowned_legacy_reports(self):
        with tempfile.TemporaryDirectory() as tmp, patch("database.history.ROOT", Path(tmp)):
            folder=Path(tmp)/"database"
            folder.mkdir()
            with sqlite3.connect(folder/"history.sqlite3") as db:
                db.execute("CREATE TABLE reports (id INTEGER PRIMARY KEY, topic TEXT, payload TEXT)")
                db.execute("INSERT INTO reports VALUES(1,'old','{}')")
            owner=register("newuser","a private passphrase", issue_invite())[0]
            self.assertEqual(history(owner),[])
