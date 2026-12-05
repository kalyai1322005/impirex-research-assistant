"""Exercise a disposable local release; requires the Caddy 2 binary and installed app dependencies."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, ExitStack
import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import secrets
import socket
import ssl
import statistics
import subprocess
import sys
import tempfile
import time

import httpx
import pyotp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from database.accounts import register, enable_factor
from database.policy import issue_invite


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def service(args, env, log):
    with log.open("ab") as out:
        child = subprocess.Popen(args, cwd=ROOT, env=env, stdout=out, stderr=out)
        try:
            yield child
        finally:
            child.terminate()
            try:
                child.wait(8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def wait_until(check, seconds=45):
    end = time.monotonic() + seconds
    while time.monotonic()<end:
        try:
            if check():
                return
        except (httpx.HTTPError, FileNotFoundError, ssl.SSLError):
            pass
        time.sleep(.2)
    raise RuntimeError("Service did not become ready in time.")


def socket_check(tls, address):
    key = base64.b64encode(secrets.token_bytes(16)).decode()
    conn = http.client.HTTPSConnection("127.0.0.1", address, context=tls, timeout=10)
    try:
        conn.request("GET", "/_stcore/stream", headers={
            "Origin": f"https://127.0.0.1:{address}", "Connection": "Upgrade", "Upgrade": "websocket",
            "Sec-WebSocket-Key":key,"Sec-WebSocket-Version":"13","Sec-WebSocket-Protocol":"streamlit"})
        response = conn.getresponse()
        expected = base64.b64encode(hashlib.sha1((key+"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        assert response.status==101 and response.getheader("Sec-WebSocket-Accept")==expected
    finally:
        conn.close()


def drill(temp, binary, clients):
    # The drill never reads an existing account database or calls a model.
    folder = temp/"live"
    folder.mkdir()
    os.environ["IMPIREX_DATA_DIR"] = str(folder)
    accounts = []
    for i in range(clients+1):
        name, password = f"drill.{i}", secrets.token_urlsafe(24)
        register(name,password,issue_invite())
        accounts.append((name,password,enable_factor(name)))
    ui, api, edge = port(), port(), port()
    env = dict(os.environ, REQUIRE_MFA="1", OPENAI_API_KEY="", STREAMLIT_BROWSER_GATHER_USAGE_STATS="false",
               DOMAIN=f"https://127.0.0.1:{edge}", STUDIO_UPSTREAM=f"127.0.0.1:{ui}",API_UPSTREAM=f"127.0.0.1:{api}",
               XDG_DATA_HOME=str(temp/"caddy-data"), XDG_CONFIG_HOME=str(temp/"caddy-config"))
    gateway = temp/"Caddyfile"
    gateway.write_text("{\n admin off\n auto_https disable_redirects\n local_certs\n skip_install_trust\n}\n"+(ROOT/"ops/Caddyfile").read_text())
    ca = temp/"caddy-data/caddy/pki/authorities/local/root.crt"
    studio_cmd = [sys.executable,"-m","streamlit","run","app.py","--server.port",str(ui),"--server.headless=true"]
    api_cmd = [sys.executable,"-m","uvicorn","api:app","--port",str(api),"--root-path","/api","--limit-concurrency","32"]
    with ExitStack() as top:
        top.enter_context(service([binary,"run","--config",str(gateway),"--adapter","caddyfile"],env,temp/"gateway.log"))
        wait_until(ca.is_file)
        tls = ssl.create_default_context(cafile=str(ca))
        client = top.enter_context(httpx.Client(base_url=f"https://127.0.0.1:{edge}", verify=tls,trust_env=False,timeout=20))
        def start(stack, settings):
            stack.enter_context(service(studio_cmd,settings,temp/"studio.log"))
            stack.enter_context(service(api_cmd,settings,temp/"api.log"))
            wait_until(lambda:client.get("/api/ready").status_code==200 and client.get("/_stcore/health").status_code==200)

        def login(account):
            name, password, secret = account
            result=client.post("/api/session",auth=(name,password),headers={"X-OTP":pyotp.TOTP(secret).now()})
            result.raise_for_status()
            return {"Authorization":"Bearer "+result.json()["access_token"]}

        with ExitStack() as live:
            start(live,env)
            assert client.get("/").headers["strict-transport-security"].startswith("max-age=")
            socket_check(tls,edge)
            assert client.get("/api/openapi.json").status_code == 200
            assert client.get("/api/reports").status_code==401
            headers=[login(acct) for acct in accounts[:-1]]
            times=[]
            def run_round(i):
                begin=time.perf_counter()
                response=client.post("/api/reports",json={"mode":"demo"},headers=headers[i])
                response.raise_for_status()
                key=response.json()["id"]
                result=client.get(f"/api/reports/{key}",headers=headers[i])
                assert result.status_code==200 and len(result.json()["findings"])==3
                pdf=client.get(f"/api/reports/{key}/pdf",headers=headers[i])
                assert pdf.status_code==200 and pdf.content.startswith(b"%PDF")
                assert client.get(f"/api/reports/{key}",headers=headers[(i+1)%clients]).status_code==404
                return (key,(time.perf_counter()-begin)*1000)
            with ThreadPoolExecutor(clients) as workers:
                for _ in range(3):
                    for key,elapsed in workers.map(run_round,range(clients)):
                        times.append(elapsed)
            ids=[{row["id"] for row in client.get("/api/reports",headers=h).json()} for h in headers]
            assert all(len(keys)==3 for keys in ids)
            subprocess.run([sys.executable,"manage.py","backup",str(temp/"snapshot.db")],cwd=ROOT,env=env,check=True)
        recovered=temp/"restored"
        recovered.mkdir()
        restart=time.monotonic()
        subprocess.run([sys.executable,"manage.py","restore",str(temp/"snapshot.db"),str(recovered/"history.sqlite3")],cwd=ROOT,env=env,check=True)
        with ExitStack() as restored:
            start(restored,dict(env,IMPIREX_DATA_DIR=str(recovered)))
            startup=time.monotonic()-restart
            socket_check(tls,edge)
            assert client.get("/api/reports",headers=headers[0]).status_code==401
            # Restored MFA replay protection remains active. Wait for the next time step.
            time.sleep(31-time.time()%30)
            for account, expected in zip(accounts,ids):
                h=login(account)
                actual=client.get("/api/reports",headers=h)
                assert actual.status_code==200 and {r["id"] for r in actual.json()}==expected
                assert client.get(f"/api/reports/{min(expected)}/pdf",headers=h).content.startswith(b"%PDF")
            assert client.get("/api/reports",headers=login(accounts[-1])).json()==[]
    return dict(simultaneous_clients=clients, rounds=3, successful_workflows=len(times), restored_reports=sum(map(len,ids)),
                workflow_median_ms=round(statistics.median(times)),workflow_p95_ms=round(sorted(times)[math.ceil(.95*len(times))-1]),
                restore_to_ready_seconds=round(startup,2),tls_verified=True,websocket_before_and_after_restart=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--caddy",default="caddy")
    parser.add_argument("--clients",type=int,default=10,choices=range(2,17))
    args=parser.parse_args()
    if not __debug__:
        raise SystemExit("Use regular Python so all drill checks execute.")
    with tempfile.TemporaryDirectory(prefix="impirex-release-") as path:
        print(json.dumps(drill(Path(path),args.caddy,args.clients), indent=2))
