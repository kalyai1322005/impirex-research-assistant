"""One-time login codes, delivered only to the account's registered address."""
import os
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from database.history import connection

hasher = PasswordHasher()


def mail_enabled():
    return os.getenv("EMAIL_LOGIN", "0") == "1"


def normalize(email):
    value = email.strip().lower()
    if len(value)>254 or not re.fullmatch(r"[a-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[a-z0-9.-]+\.[a-z]{2,63}", value):
        raise ValueError("Enter a valid email address.")
    return value


def deliver(address, code):
    host = os.getenv("SMTP_HOST")
    sender = os.getenv("SMTP_FROM")
    if not (host and sender):
        raise ValueError("Email delivery needs SMTP_HOST and SMTP_FROM in the server configuration.")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, address, "Your ImpireX sign-in code"
    msg.set_content(f"Your sign-in code is {code}. It expires in 10 minutes and works once.")
    with smtplib.SMTP_SSL(host, int(os.getenv("SMTP_PORT","465")), timeout=12, context=ssl.create_default_context()) as smtp:
        if os.getenv("SMTP_USER"):
            smtp.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASSWORD",""))
        smtp.send_message(msg)


def send_code(owner):
    now = int(time.time())
    with connection() as db:
        row = db.execute("SELECT email FROM mailboxes WHERE owner=?", (owner,)).fetchone()
        if not row:
            raise ValueError("This account has no email address. Ask the workspace administrator to link one.")
        prior = db.execute("SELECT sent FROM email_codes WHERE owner=?", (owner,)).fetchone()
        if prior and now-prior[0]<60:
            raise ValueError("Please wait one minute before requesting another email.")
        code = f"{secrets.randbelow(1000000):06d}"
        hashed = hasher.hash(code)
        db.execute("INSERT OR REPLACE INTO email_codes VALUES(?,?,?,0)", (owner,hashed,now))
    try:
        deliver(row[0],code)
    except Exception:
        with connection() as db:
            db.execute("UPDATE email_codes SET tries=5 WHERE owner=? AND hash=?", (owner,hashed))
        raise ValueError("Email delivery failed. The administrator should check the SMTP host, TLS port and sender credentials.") from None


def consume(db, owner, code):
    row = db.execute("SELECT hash,sent,tries FROM email_codes WHERE owner=?", (owner,)).fetchone()
    if not row or time.time()-row[1]>=600 or row[2]>=5:
        return False
    db.execute("UPDATE email_codes SET tries=tries+1 WHERE owner=?", (owner,))
    try:
        ok = bool(re.fullmatch(r"[0-9]{6}", code)) and hasher.verify(row[0],code)
    except VerifyMismatchError:
        ok = False
    if ok:
        db.execute("UPDATE email_codes SET tries=5 WHERE owner=?", (owner,))
    return ok
