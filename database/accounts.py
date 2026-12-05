import re
import time
import os
import pyotp
import hmac
from database.policy import digest, event
from database.mail import mail_enabled, normalize, send_code, consume
import sqlite3
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from database.history import connection

hasher = PasswordHasher()
dummy = hasher.hash("unused comparison value")


def register(username, password, invite="", email=""):
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z0-9_.-]{3,40}", username):
        raise ValueError("Use 3–40 letters, numbers, dots, dashes or underscores for your username.")
    if not 12 <= len(password) <= 128:
        raise ValueError("Use a password of 12–128 characters.")
    address = normalize(email) if email or mail_enabled() else ""
    if not invite:
        raise ValueError("An invitation from your workspace administrator is required.")
    try:
        with connection() as db:
            if not db.execute("DELETE FROM invites WHERE digest=? AND expires>?", (digest(invite.strip()), time.time())).rowcount:
                raise ValueError("This invitation is invalid, expired or already used.")
            secret = hasher.hash(password)
            user_id = db.execute("INSERT INTO users(username,secret) VALUES (?,?)", (username, secret)).lastrowid
            if address:
                db.execute("INSERT INTO mailboxes VALUES(?,?)", (user_id,address))
            event(db, "account_created", user_id)
    except sqlite3.IntegrityError:
        raise ValueError("This username or email is already in use.") from None
    return user_id, username, False


def enabled(owner):
    with connection() as db:
        return db.execute("SELECT 1 FROM users WHERE id=? AND id NOT IN (SELECT owner FROM suspended)", (owner,)).fetchone() is not None


def set_access(username, active):
    with connection() as db:
        row = db.execute("SELECT id FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
        if not row:
            raise ValueError("Unknown account.")
        if active:
            db.execute("DELETE FROM suspended WHERE owner=?", row)
        else:
            db.execute("INSERT OR IGNORE INTO suspended VALUES(?)", row)
            db.execute("DELETE FROM sessions WHERE owner=?", row)
        event(db, "account_enabled" if active else "account_suspended", row[0])


def enable_factor(username):
    secret = pyotp.random_base32()
    with connection() as db:
        row = db.execute("SELECT id FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
        if not row:
            raise ValueError("Unknown account.")
        db.execute("INSERT OR REPLACE INTO factors VALUES(?,?,-1)", (row[0], secret))
        db.execute("DELETE FROM sessions WHERE owner=?", (row[0],))
        event(db, "factor_provisioned", row[0])
    return secret


def _check(username, password, otp="", email_code="", *, delivery=False):
    username = username.strip().lower()
    now = int(time.time())
    with connection() as db:
        db.execute("DELETE FROM throttle WHERE expires<=?", (now,))
        key = digest(username)
        db.execute("INSERT OR IGNORE INTO throttle VALUES(?,?,0)", (key, now+300))
        if not db.execute("UPDATE throttle SET n=n+1 WHERE username=? AND n<5", (key,)).rowcount:
            return None
        row = db.execute("SELECT id,username,dark,secret FROM users WHERE username=?", (username,)).fetchone()
    try:
        ok = len(password)<=128 and hasher.verify(row[3] if row else dummy, password)
    except VerifyMismatchError:
        ok = False
    with connection() as db:
        if row and db.execute("SELECT 1 FROM suspended WHERE owner=?", (row[0],)).fetchone():
            ok = False
        if row and ok and delivery:
            # Return only to the delivery wrapper. No session is issued at this stage.
            return row[0]
        if row and ok and mail_enabled():
            ok = consume(db, row[0], email_code)
        if row and ok:
            factor = db.execute("SELECT secret,last_step FROM factors WHERE owner=?", (row[0],)).fetchone()
            if factor:
                step = int(time.time())//30
                match = None
                if re.fullmatch(r"[0-9]{6}", otp):
                    generator = pyotp.TOTP(factor[0])
                    match = next((n for n in (step, step-1, step+1) if n>factor[1] and hmac.compare_digest(generator.at(n*30), otp)), None)
                ok = match is not None
                if ok:
                    db.execute("UPDATE factors SET last_step=? WHERE owner=?", (match,row[0]))
            elif os.getenv("REQUIRE_MFA") == "1":
                ok = False
        if row and ok:
            db.execute("DELETE FROM throttle WHERE username=?", (key,))
            event(db, "login_success", row[0])
            return row[:3]
        event(db, "login_failed", row[0] if row else None)
    return None


def theme(user_id, dark):
    with connection() as db:
        db.execute("UPDATE users SET dark=? WHERE id=?", (int(dark), user_id))


def authenticate(username, password, otp="", email_code=""):
    return _check(username, password, otp, email_code)


def request_email(username, password):
    if not mail_enabled():
        raise ValueError("Email sign-in is disabled.")
    owner = _check(username, password, delivery=True)
    if owner:
        send_code(owner)


def link_email(username, address):
    address = normalize(address)
    with connection() as db:
        user = db.execute("SELECT id FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
        if not user:
            raise ValueError("Unknown username.")
        db.execute("INSERT INTO mailboxes VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET email=excluded.email", (user[0],address))
        db.execute("DELETE FROM email_codes WHERE owner=?", user)
        db.execute("DELETE FROM sessions WHERE owner=?", user)
        event(db,"mailbox_linked",user[0])
