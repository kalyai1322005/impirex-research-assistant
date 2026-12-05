"""Local operator commands. Keep backups and authenticator secrets private."""
import argparse
import json
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from database.accounts import enable_factor, set_access, link_email
from database.policy import issue_invite
from database.history import connection, database_path


def copy_database(source, target, *, restore=False):
    source, target = Path(source).resolve(), Path(target).resolve()
    if not source.is_file():
        raise ValueError("Source database is missing.")
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro", uri=True)) as original:
        if original.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("Source integrity check failed.")
        if not {"reports","users"}.issubset(r[0] for r in original.execute("SELECT name FROM sqlite_master WHERE type='table'")):
            raise ValueError("Expected an ImpireX account database.")
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        try:
            with closing(sqlite3.connect(target)) as copied:
                original.backup(copied)
                if restore:
                    with copied:
                        tables = {r[0] for r in copied.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                        if "email_codes" in tables:
                            copied.execute("DELETE FROM email_codes")
                        if "signup_requests" in tables:
                            copied.execute("DELETE FROM signup_requests")
                        if "sessions" in tables:
                            copied.execute("DELETE FROM sessions")
                        if "invites" in tables:
                            copied.execute("DELETE FROM invites")
                if copied.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Copy failed validation.")
        except BaseException:
            target.unlink(missing_ok=True)
            raise


def check_model(client, model, chat):
    stage = "Model list"
    try:
        available = sorted(item.id for item in client.models.list())
        if model not in available:
            raise SystemExit(f"{model} is absent from the provider list. Available model IDs: "
                             + (", ".join(available) or "(none)"))
        print("Model listed:", model)
        if chat:
            stage = "JSON chat"
            result = client.chat.completions.create(
                model=model, max_completion_tokens=1200, response_format={"type": "json_object"},
                messages=[{"role": "user", "content": 'Return the JSON object {"ok": true}.'}],
            )
            if json.loads(result.choices[0].message.content) != {"ok": True}:
                raise SystemExit("JSON chat returned an unexpected answer.")
            print("JSON chat passed.")
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        hint = {401: "Replace the rejected key in .env.",
                403: "Check the provider project permissions for this key and model.",
                404: "Check the provider endpoint and model ID.",
                429: "Check the provider rate and usage limits."}.get(status, "Check the provider connection and response format.")
        raise SystemExit(f"{stage} failed ({status or type(exc).__name__}). {hint}") from None


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest="cmd", required=True)
    cmds.add_parser("invite")
    cmds.add_parser("account-status").add_argument("username")
    cmds.add_parser("check-model").add_argument("--chat", action="store_true",
        help="Also send one small JSON generation request using provider quota.")
    mailbox = cmds.add_parser("link-email")
    mailbox.add_argument("username")
    mailbox.add_argument("email")
    cmds.add_parser("audit")
    for name in ("suspend", "enable"):
        cmds.add_parser(name).add_argument("username")
    cmds.add_parser("enroll-mfa").add_argument("username")
    cmds.add_parser("backup").add_argument("destination")
    restore = cmds.add_parser("restore")
    restore.add_argument("snapshot")
    restore.add_argument("new_destination")
    args = cli.parse_args()
    if args.cmd == "invite":
        print(issue_invite())
    elif args.cmd == "account-status":
        print("Database:", database_path().resolve())
        if not database_path().is_file():
            print("No account database exists in this location.")
            return
        with connection() as db:
            found = db.execute("SELECT 1 FROM users WHERE username=?", (args.username.strip().lower(),)).fetchone()
        print("Account found." if found else "Account absent from this database.")
    elif args.cmd == "link-email":
        link_email(args.username,args.email)
        print("Mailbox linked. Restart the UI to close existing browser sessions.")
    elif args.cmd == "check-model":
        from config import model_settings, ProviderConfigError
        from openai import OpenAI
        try:
            key,url,model = model_settings()
        except ProviderConfigError as exc:
            raise SystemExit(str(exc)) from None
        with OpenAI(api_key=key, base_url=url, timeout=45, max_retries=0) as client:
            check_model(client, model, args.chat)
    elif args.cmd in ("enable","suspend"):
        set_access(args.username, args.cmd == "enable")
    elif args.cmd == "enroll-mfa":
        print("Enter this new setup key in the user's authenticator using time-based codes:")
        print(enable_factor(args.username))
    elif args.cmd == "backup":
        copy_database(database_path(), args.destination)
    elif args.cmd == "restore":
        copy_database(args.snapshot, args.new_destination, restore=True)
    else:
        with connection() as db:
            for row in db.execute("SELECT datetime(at,'unixepoch'),action,owner FROM events ORDER BY id DESC LIMIT 100"):
                print(*row)


if __name__ == "__main__":
    main()
