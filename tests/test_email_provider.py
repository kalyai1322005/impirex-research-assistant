import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from api import app
from database.accounts import register, authenticate, enable_factor
from database.mail import mail_enabled
from database.policy import issue_invite
from database.history import connection
from config import model_settings, ProviderConfigError
import pyotp


class EmailProviderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"IMPIREX_DATA_DIR":directory.name,"EMAIL_LOGIN":"1","REQUIRE_MFA":"0"})
        env.start()
        self.addCleanup(env.stop)
        self.auth = ("tester", "a long private password")
        register(*self.auth, issue_invite(), "person@example.org")
        self.client=TestClient(app)

    def challenge(self):
        with patch("database.mail.deliver") as transport:
            out=self.client.post("/session/email-code",auth=self.auth)
            self.assertEqual(out.status_code,202)
            address,code=transport.call_args.args
            self.assertEqual(address,"person@example.org")
            return code

    def test_required_and_single_use(self):
        self.assertEqual(self.client.get("/reports",auth=self.auth).status_code,401)
        code=self.challenge()
        out=self.client.post("/session",auth=self.auth,headers={"X-Email-Code":code})
        self.assertEqual(out.status_code,200)
        self.assertEqual(self.client.post("/session",auth=self.auth,headers={"X-Email-Code":code}).status_code,401)

    def test_expiry_and_cooldown(self):
        code=self.challenge()
        self.assertEqual(self.client.post("/session/email-code",auth=self.auth).status_code,400)
        with connection() as db:
            db.execute("UPDATE email_codes SET sent=0")
        self.assertIsNone(authenticate(*self.auth,email_code=code))

    def test_email_cannot_replace_enrolled_factor(self):
        secret=enable_factor("tester")
        code=self.challenge()
        self.assertIsNone(authenticate(*self.auth,email_code=code))
        with connection() as db:
            db.execute("UPDATE email_codes SET sent=0")
        code=self.challenge()
        self.assertTrue(authenticate(*self.auth,pyotp.TOTP(secret).now(),code))

    def test_wrong_password_sends_nothing(self):
        with patch("database.mail.deliver") as transport:
            self.client.post("/session/email-code",auth=("tester","wrong"))
            transport.assert_not_called()

    def test_groq_mismatch_and_corrected_routing(self):
        with patch.dict(os.environ,{"OPENAI_API_KEY":"gsk_test_fixture","OPENAI_MODEL":"gpt-4o-mini","OPENAI_BASE_URL":""}):
            with self.assertRaises(ProviderConfigError):
                model_settings()
            os.environ["OPENAI_MODEL"]="openai/gpt-oss-20b"
            _,url,model=model_settings()
            self.assertEqual(url,"https://api.groq.com/openai/v1")
            self.assertEqual(model,"openai/gpt-oss-20b")
