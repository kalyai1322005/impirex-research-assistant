from typing import Literal
from fastapi import FastAPI, HTTPException, Response, Depends
from pydantic import BaseModel, Field
from agents.report_generator import pdf
from database.history import get, history, save
from config import DEMO
from database.policy import QuotaExceeded, digest
from database.history import connection
from fastapi import Header
from fastapi.responses import JSONResponse
import sqlite3
import secrets
import time
from research_service import run_for, answer_for
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from database.accounts import authenticate, request_email

app = FastAPI(title="ImpireX Research Assistant")


@app.get("/ready", include_in_schema=False)
def readiness():
    try:
        with connection() as db:
            # Verify the persistent store accepts writes, then discard the probe.
            db.execute("SAVEPOINT probe")
            db.execute("INSERT INTO events(at,action) VALUES(0,'readiness')")
            db.execute("ROLLBACK TO probe")
            db.execute("RELEASE probe")
    except (OSError, sqlite3.Error):
        raise HTTPException(503, "Storage unavailable") from None
    return {"status": "ready"}


@app.exception_handler(QuotaExceeded)
async def quota_error(request, exc):
    return JSONResponse(status_code=429, content={"detail": str(exc)})


def password_identity(credentials: HTTPBasicCredentials = Depends(HTTPBasic()), x_otp: str = Header(""), x_email_code: str = Header("")):
    user = authenticate(credentials.username, credentials.password, x_otp, x_email_code)
    if not user:
        raise HTTPException(401, "Sign-in failed")
    return user[0]


@app.post("/session/email-code", status_code=202)
def email_challenge(credentials: HTTPBasicCredentials = Depends(HTTPBasic())):
    try:
        request_email(credentials.username, credentials.password)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from None
    return {"detail":"Check your registered inbox if your credentials are valid."}


@app.post("/session")
def session(owner=Depends(password_identity)):
    token = secrets.token_urlsafe(32)
    with connection() as db:
        db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
        db.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), owner, int(time.time())+1800))
    return {"access_token": token, "token_type":"bearer","expires_in":1800}


def identity(authorization: str = Header(""), credentials: HTTPBasicCredentials = Depends(HTTPBasic(auto_error=False))):
    if authorization.startswith("Bearer "):
        with connection() as db:
            row = db.execute("SELECT owner FROM sessions WHERE token=? AND expires>?", (digest(authorization[7:]), time.time())).fetchone()
        if row:
            return row[0]
    elif credentials:
        return password_identity(credentials, "", "")
    raise HTTPException(401, "Sign in to access reports.")


@app.delete("/session", status_code=204)
def end_session(authorization: str = Header("")):
    if authorization.startswith("Bearer "):
        with connection() as db:
            db.execute("DELETE FROM sessions WHERE token=?", (digest(authorization[7:]),))


class Topic(BaseModel):
    topic: str = Field(default=DEMO, min_length=1, max_length=500)
    mode: Literal["demo", "live"] = "demo"


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)


@app.post("/reports")
def create(body: Topic, owner=Depends(identity)):
    if not body.topic.strip():
        raise HTTPException(422, "Enter a research topic.")
    r = run_for(owner, body.topic, body.mode)
    return {"id": save(r, owner), "report": r}


@app.get("/reports")
def listing(owner=Depends(identity)):
    return [{"id": i, "topic": t} for i, t in history(owner)]


@app.get("/reports/{key}")
def report(key: int, owner=Depends(identity)):
    r = get(key, owner)
    if r is None:
        raise HTTPException(404, "Unknown report")
    return r


@app.get("/reports/{key}/pdf")
def download(key: int, owner=Depends(identity)):
    return Response(pdf(report(key, owner)), media_type="application/pdf")


@app.post("/reports/{key}/questions")
def follow_up(key: int, body: Question, owner=Depends(identity)):
    return {"answer": answer_for(owner, report(key, owner), body.question)}
