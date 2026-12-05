from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch
import pyotp
from fastapi.testclient import TestClient

from api import app
from database.accounts import authenticate, enable_factor, register
from database.history import connection, database_path, get, save
from database.policy import acting_as, issue_invite, QuotaExceeded, reserve_call, usage
from evaluate import evaluate
from manage import copy_database
from agents.fact_checker import verdict
from rag.passages import select_passages
from research_service import run_for


class PilotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        env = patch.dict(os.environ, {"IMPIREX_DATA_DIR":tmp.name, "DAILY_MODEL_CALLS":"3", "REQUIRE_MFA":"0"})
        env.start()
        self.addCleanup(env.stop)
        self.password = "local testing phrase"
        self.owner = register("reader", self.password, issue_invite())[0]

    def test_invites_are_required_atomic_and_expire(self):
        with self.assertRaises(ValueError):
            register("other", self.password)
        code = issue_invite()
        def signup(i):
            try:
                register(f"member{i}", self.password, code)
                return 1
            except ValueError:
                return 0
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(signup,range(2))),1)
        old = issue_invite()
        with connection() as db:
            db.execute("UPDATE invites SET expires=0")
        with self.assertRaises(ValueError):
            register("late", self.password, old)

    def test_throttle_expires(self):
        for _ in range(5):
            self.assertIsNone(authenticate("reader","incorrect"))
        self.assertIsNone(authenticate("reader",self.password))
        with connection() as db:
            db.execute("UPDATE throttle SET expires=0")
        self.assertTrue(authenticate("reader",self.password))

    def test_mfa_session_and_logout(self):
        with patch.dict(os.environ,{"REQUIRE_MFA":"1"}):
            self.assertIsNone(authenticate("reader",self.password))
        secret = enable_factor("reader")
        client = TestClient(app)
        code = pyotp.TOTP(secret).now()
        session = client.post("/session",auth=("reader",self.password),headers={"X-OTP":code})
        self.assertEqual(session.status_code,200)
        self.assertIsNone(authenticate("reader",self.password,code))
        h = {"Authorization":"Bearer "+session.json()["access_token"]}
        self.assertEqual(client.get("/reports",headers=h).status_code,200)
        self.assertEqual(client.delete("/session",headers=h).status_code,204)
        self.assertEqual(client.get("/reports",headers=h).status_code,401)

    def test_parallel_quota(self):
        def reserve(_):
            with acting_as(self.owner):
                try:
                    reserve_call()
                    return 1
                except QuotaExceeded:
                    return 0
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(sum(pool.map(reserve,range(10))),3)
        self.assertEqual(usage(self.owner),3)

    def test_model_limit_reaches_graph_before_network(self):
        with patch.dict(os.environ,{"DAILY_MODEL_CALLS":"0","OPENAI_API_KEY":"test-placeholder"}), patch("openai.OpenAI") as provider:
            with self.assertRaises(QuotaExceeded):
                run_for(self.owner,"How do solar cells work?", "live")
            provider.assert_not_called()

    def test_qa_uses_same_model_limit(self):
        r = dict(topic="Test",mode="live",sources=[dict(id="S1",abstract="Editors reviewed the report.")])
        key = save(r,self.owner)
        with patch.dict(os.environ,{"DAILY_MODEL_CALLS":"0","OPENAI_API_KEY":"test-placeholder"}):
            client=TestClient(app)
            response=client.post(f"/reports/{key}/questions",auth=("reader",self.password),json={"question":"What did editors review?"})
            self.assertEqual(response.status_code,429)

    def test_restore_preserves_history_and_owner(self):
        key = save(dict(topic="Backup example"),self.owner)
        copy_database(database_path(),self.root/"backup.db")
        copy_database(self.root/"backup.db",self.root/"recovered.db")
        with self.assertRaises(FileExistsError):
            copy_database(self.root/"backup.db",self.root/"recovered.db")
        with sqlite3.connect(self.root/"recovered.db") as db:
            self.assertEqual(db.execute("SELECT topic,owner FROM reports WHERE id=?",(key,)).fetchone(),("Backup example",self.owner))

    def test_window_selection_and_search_listing_exclusion(self):
        text = "Background only. "*110 + "The orbiter identified water ice deposits."
        sources = [dict(id="S1",title="Mission",abstract=text),dict(id="S2",title="Water ice deposits",abstract="Search result",type=["search excerpt"])]
        chosen=select_passages("water ice deposits",sources)
        self.assertEqual([d["id"] for d in chosen],["S1"])
        self.assertIn("water ice deposits",chosen[0]["abstract"])
        self.assertEqual(verdict("Claim",[{"source":"S1","quote":"The","stance":"supports"}],chosen)["status"],"unsupported")

    def test_suspension_revokes_existing_token(self):
        from database.accounts import set_access
        client=TestClient(app)
        token=client.post("/session",auth=("reader",self.password)).json()["access_token"]
        set_access("reader",False)
        self.assertEqual(client.get("/reports",headers={"Authorization":"Bearer "+token}).status_code,401)
        self.assertIsNone(authenticate("reader",self.password))
        set_access("reader",True)
        self.assertTrue(authenticate("reader",self.password))

    def test_workspace_quota_spans_accounts(self):
        second=register("other", self.password, issue_invite())[0]
        with patch.dict(os.environ,{"WORKSPACE_DAILY_MODEL_CALLS":"1"}):
            with acting_as(self.owner):
                reserve_call()
            with acting_as(second), self.assertRaises(QuotaExceeded):
                reserve_call()

    def test_reference_questions(self):
        rows=evaluate()
        self.assertEqual(sum(target==chosen for _,target,chosen in rows),len(rows))
