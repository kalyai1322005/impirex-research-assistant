import json
import sqlite3
import os
from pathlib import Path
from contextlib import closing, contextmanager
from config import ROOT


def database_path():
    return Path(os.environ.get("IMPIREX_DATA_DIR", ROOT / "database")) / "history.sqlite3"


@contextmanager
def connection():
    with closing(sqlite3.connect(database_path(), timeout=15)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, secret TEXT NOT NULL, dark INTEGER DEFAULT 0)")
        db.execute("CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, topic TEXT, payload TEXT, owner INTEGER)")
        if "owner" not in {r[1] for r in db.execute("PRAGMA table_info(reports)")}:
            db.execute("ALTER TABLE reports ADD COLUMN owner INTEGER")
        db.execute("CREATE INDEX IF NOT EXISTS owned_reports ON reports(owner, id)")
        db.execute("CREATE TABLE IF NOT EXISTS invites (digest TEXT PRIMARY KEY, expires INTEGER NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS throttle (username TEXT PRIMARY KEY, expires INTEGER, n INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, at INTEGER, action TEXT, owner INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS usage (owner INTEGER, day TEXT, n INTEGER, PRIMARY KEY(owner,day))")
        db.execute("CREATE TABLE IF NOT EXISTS factors (owner INTEGER PRIMARY KEY, secret TEXT, last_step INTEGER DEFAULT -1)")
        db.execute("CREATE TABLE IF NOT EXISTS suspended (owner INTEGER PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, owner INTEGER, expires INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS mailboxes (owner INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS email_codes (owner INTEGER PRIMARY KEY, hash TEXT NOT NULL, sent INTEGER, tries INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS signup_requests (token TEXT PRIMARY KEY,address TEXT,sent INTEGER,hash TEXT,tries INTEGER)")
        yield db


def save(report, owner):
    with connection() as db:
        from database.policy import event
        event(db, "report_saved", owner)
        return db.execute("INSERT INTO reports(topic,payload,owner) VALUES (?,?,?)", (report["topic"], json.dumps(report), owner)).lastrowid


def history(owner):
    with connection() as db:
        return db.execute("SELECT id, topic FROM reports WHERE owner=? ORDER BY id DESC", (owner,)).fetchall()


def get(key, owner):
    with connection() as db:
        row = db.execute("SELECT payload FROM reports WHERE id=? AND owner=?", (key, owner)).fetchone()
    return json.loads(row[0]) if row else None
