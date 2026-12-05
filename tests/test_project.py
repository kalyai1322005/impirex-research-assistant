import tempfile
import unittest
from database.policy import issue_invite
from pathlib import Path
from unittest.mock import patch
from database.accounts import register
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest
from api import app
from agents.fact_checker import verdict


class ProjectTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        (root / "database").mkdir()
        p = patch("database.history.ROOT", root)
        p.start()
        self.addCleanup(p.stop)

    def test_api_demo(self):
        register("tester", "sample passphrase", issue_invite())
        client = TestClient(app)
        client.auth = ("tester","sample passphrase")
        response = client.post("/reports", json={})
        self.assertEqual(response.status_code, 200)
        key = response.json()["id"]
        url = f"/reports/{key}"
        findings = client.get(url).json()["findings"]
        self.assertEqual([f["status"] for f in findings], ["supported by retrieved evidence", "conflicting evidence", "unsupported"])
        self.assertEqual(client.get("/reports").json()[0]["id"], key)
        self.assertTrue(client.get(url + "/pdf").content.startswith(b"%PDF"))
        self.assertIn("40 editors", client.post(url + "/questions", json={"question":"How many editors?"}).json()["answer"])
        self.assertEqual(client.get("/reports/999").status_code, 404)

    def test_invalid_evidence(self):
        sources = [dict(id="S1", abstract="No decrease observed.")]
        items = [dict(source="S9", quote="No decrease observed.", stance="supports"),
                 dict(source="S1", quote="Invented quotation", stance="supports")]
        self.assertEqual(verdict("Time decreased", items, sources)["status"], "unsupported")
        items.append(dict(source="S1", quote="No decrease observed.", stance="disputes"))
        self.assertEqual(verdict("Time decreased", items, sources)["status"], "contradicted")

    def test_live_with_mock_providers(self):
        from workflow.graph import research
        from rag.retriever import answer
        row = dict(title="Evaluation", url="https://example.org/paper", abstract="Editors saved time.",
                   author="A", year="2024", journal="Test Journal", type=["Journal Article"])
        with patch("agents.manager.ask", return_value={"queries":["editing"]}), \
             patch("agents.researcher.search", return_value=[row, row]), \
             patch("rag.quick.web_sources", return_value=[]), \
             patch("agents.researcher.search_encyclopedia", side_effect=TimeoutError()), \
             patch("agents.fact_checker.ask", side_effect=[{"claims":["Editors saved time."]},
                   {"evidence":[dict(source="S1", quote=row["abstract"], stance="supports")]}]):
            r = research("Editing", "live")
        self.assertEqual(len(r["sources"]), 1)
        self.assertEqual(len(r["warnings"]), 1)
        self.assertEqual(r["findings"][0]["status"], "supported by retrieved evidence")
        with patch("rag.retriever.ask", return_value={"indices":[0]}):
            self.assertEqual(answer(r, "Editors?"), "[S1] Editors saved time.")

    def test_dashboard(self):
        ui = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
        ui.radio[0].set_value("Create account").run()
        ui.text_input[0].set_value("tester")
        ui.text_input[1].set_value("sample passphrase")
        ui.text_input[2].set_value(issue_invite())
        next(b for b in ui.button if b.label=="Create account").click().run()
        next(b for b in ui.button if "Atlas" in b.label).click().run()
        self.assertFalse(ui.exception)
        self.assertTrue(any("conflicting evidence" in str(w.value) for w in ui.caption))
        ui.chat_input[0].set_value("How many editors?").run()
        self.assertFalse(ui.exception)
        self.assertIn("40 editors", ui.chat_message[-1].markdown[0].value)
