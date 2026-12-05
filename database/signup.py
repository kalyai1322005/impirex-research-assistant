"""Self-service enrollment issues an internal invitation only after inbox verification."""
import os
import time
import secrets
from argon2.exceptions import VerifyMismatchError
from database.history import connection
from database.mail import normalize, hasher, deliver, mail_enabled
from database.policy import digest


def available():
    return os.getenv("PUBLIC_SIGNUP")=="1" and mail_enabled() and os.getenv("REQUIRE_MFA")!="1"


def request_signup(address):
    if not available():
        raise ValueError("Public registration is disabled.")
    address = normalize(address)
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1000000):06d}"
    with connection() as db:
        db.execute("DELETE FROM signup_requests WHERE sent<?",(now-3600,))
        recent = db.execute("SELECT COUNT(*), MAX(sent) FROM signup_requests WHERE address=?", (address,)).fetchone()
        total = db.execute("SELECT COUNT(*) FROM signup_requests").fetchone()[0]
        if total>=60 or recent[0]>=3 or (recent[1] and recent[1]>now-60):
            raise ValueError("Too many registration requests. Try later or use the public demo.")
        db.execute("INSERT INTO signup_requests VALUES(?,?,?,?,0)",(digest(token),address,now,hasher.hash(code)))
    try:
        deliver(address, code)
    except Exception:
        raise ValueError("Email delivery is unavailable. Try later.") from None
    return token


def prove(token, address, code):
    if not available():
        raise ValueError("Public registration is disabled.")
    address=normalize(address)
    with connection() as db:
        key=digest(token)
        row=db.execute("SELECT hash FROM signup_requests WHERE token=? AND address=? AND sent>? AND tries<5",(key,address,time.time()-600)).fetchone()
        if row:
            db.execute("UPDATE signup_requests SET tries=tries+1 WHERE token=?",(key,))
            try:
                if len(code)==6 and code.isascii() and code.isdigit() and hasher.verify(row[0],code):
                    db.execute("UPDATE signup_requests SET tries=5 WHERE token=?",(key,))
                    invite=secrets.token_urlsafe(32)
                    db.execute("INSERT INTO invites VALUES(?,?)",(digest(invite),int(time.time())+60))
                    return invite
            except VerifyMismatchError:
                pass
    raise ValueError("Incorrect or expired signup code.")
