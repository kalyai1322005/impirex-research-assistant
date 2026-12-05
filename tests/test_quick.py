from io import BytesIO
import tempfile
import unittest
from database.policy import issue_invite
from pathlib import Path
from unittest.mock import patch
from database.accounts import register
from streamlit.testing.v1 import AppTest
from rag.quick import LookupFailure, silver_question, silver_report


class QuickTests(unittest.TestCase):
    def test_silver_benchmark(self):
        self.assertTrue(silver_question("present silver prize in India"))
        self.assertFalse(silver_question("Why did the silver price rise?"))
        data = b"""<input id="HdnSilver" value='{"labels":["02/10/2024"],"silverRate":[92000]}'>"""
        with patch("rag.quick.urlopen", return_value=BytesIO(data)):
            result = silver_report("silver price")
        self.assertEqual(result["per_kg"],92000)
        self.assertIn("92.00 per gram", result["conclusion"])
        self.assertTrue(result["warnings"])

    def test_new_question_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch("database.history.ROOT", Path(tmp)):
            (Path(tmp)/"database").mkdir()
            ui = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py")).run()
            ui.radio[0].set_value("Create account").run()
            ui.text_input[0].set_value("tester")
            ui.text_input[1].set_value("sample passphrase")
            ui.text_input[2].set_value(issue_invite())
            next(b for b in ui.button if b.label=="Create account").click().run()
            self.assertFalse(ui.text_input[0].disabled)
            next(b for b in ui.button if "Atlas" in b.label).click().run()
            self.assertTrue(ui.chat_input)
            with patch("rag.quick.web_sources", return_value=[dict(id="S1", title="Solar cells", author="Test", abstract="Cells convert sunlight.",url="https://example.org",year="",signals=[])]):
                ui.text_input[0].set_value("What are solar cells?")
                next(b for b in ui.button if b.label=="Search").click().run()
                self.assertTrue(any(x.value=="What are solar cells?" for x in ui.subheader))
            with patch("workflow.graph.silver_report", side_effect=LookupFailure("IBJA unavailable")):
                next(b for b in ui.button if b.label=="India silver price").click().run()
                self.assertTrue(ui.error)
                self.assertFalse(ui.chat_input)
            ui.selectbox[0].select_index(0).run()
            next(b for b in ui.button if b.label=="Open saved report").click().run()
            self.assertTrue(ui.chat_input)
            self.assertFalse(ui.exception)
