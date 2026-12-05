import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from database import signup
from database.accounts import register


class PublicTests(unittest.TestCase):
    def test_guest_demo_without_login_or_model(self):
        with patch("config.reserve_call",create=True), patch("openai.OpenAI",side_effect=AssertionError):
            ui=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"public_demo.py"),default_timeout=30).run()
            next(b for b in ui.button if "Atlas" in b.label).click().run()
            self.assertFalse(ui.exception)
            self.assertTrue(ui.get("download_button"))

    def test_self_service_signup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,dict(IMPIREX_DATA_DIR=tmp,PUBLIC_SIGNUP="1",EMAIL_LOGIN="1",REQUIRE_MFA="0")), patch("database.signup.deliver") as mail:
            address="visitor@example.org"
            token=signup.request_signup(address)
            code=mail.call_args.args[1]
            with self.assertRaises(ValueError):
                signup.prove(token,"other@example.org",code)
            with self.assertRaises(ValueError):
                signup.request_signup(address)
            invite=signup.prove(token,address,code)
            self.assertTrue(register("visitor","a private password",invite,address))
            with self.assertRaises(ValueError):
                signup.prove(token,address,code)
