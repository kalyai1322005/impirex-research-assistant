"""Local pilot policies shared by Streamlit and FastAPI."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import hashlib
import os
import secrets
import time
from database.history import connection

principal = ContextVar("model_principal", default=None)


class QuotaExceeded(ValueError):
    pass


def event(db, action, owner=None):
    db.execute("INSERT INTO events(at,action,owner) VALUES(?,?,?)", (int(time.time()), action, owner))


def issue_invite():
    code = secrets.token_urlsafe(24)
    with connection() as db:
        db.execute("DELETE FROM invites WHERE expires<=?", (time.time(),))
        db.execute("INSERT INTO invites VALUES (?,?)", (digest(code), int(time.time())+86400))
        event(db, "invite_created")
    return code


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


@contextmanager
def acting_as(owner):
    token = principal.set(owner)
    try:
        yield
    finally:
        principal.reset(token)


def limit():
    return max(0, int(os.environ.get("DAILY_MODEL_CALLS", "25")))


def day():
    return datetime.now(timezone.utc).date().isoformat()


def usage(owner):
    with connection() as db:
        row = db.execute("SELECT n FROM usage WHERE owner=? AND day=?", (owner, day())).fetchone()
    return row[0] if row else 0


def reserve_call():
    owner = principal.get()
    if owner is None:
        raise PermissionError("Model calls require an authenticated account.")
    with connection() as db:
        today = day()
        if db.execute("SELECT 1 FROM suspended WHERE owner=?", (owner,)).fetchone():
            raise PermissionError("This account is suspended.")
        total = db.execute("SELECT COALESCE(SUM(n),0) FROM usage WHERE day=?", (today,)).fetchone()[0]
        if total >= max(0, int(os.getenv("WORKSPACE_DAILY_MODEL_CALLS","250"))):
            raise QuotaExceeded("The workspace reached its daily model allowance. Quick search is available.")
        db.execute("INSERT OR IGNORE INTO usage VALUES(?,?,0)", (owner, today))
        updated = db.execute("UPDATE usage SET n=n+1 WHERE owner=? AND day=? AND n<?", (owner, today, limit())).rowcount
        if not updated:
            raise QuotaExceeded("Daily model allowance reached. Quick search is still available. The allowance resets at 00:00 UTC.")
        event(db, "model_call_reserved", owner)
