# ImpireX | Multi-Agent AI Research Assistant

An editable research desk with three ways to explore a question. Quick search returns public web excerpts without a model key. Deep research runs the six-stage verification workflow with your configured model. Explore the Atlas demo runs a fictional offline example. Your latest three reports appear on the home screen. Your full history is in the sidebar.

## Start on Windows

Use 64-bit Python 3.11 or 3.12 (tested with 3.12). Extract the ZIP, open the folder containing app.py in VS Code, open Terminal, and run these PowerShell commands. If the Python launcher uses a different version, select the installed version in the first command.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py invite
.\.venv\Scripts\python.exe -m streamlit run app.py
~~~

Open the local address printed by Streamlit. Choose **Create account**, paste the invitation code printed by the terminal, choose a username and a password of at least 12 characters, and submit. Each invite works once and expires after 24 hours. Existing accounts can sign in directly. Sign in with the same credentials on your next visit. Use the sun/moon button to change appearance. Your choice is saved with your account. Type your question and select **Search**. For the offline walkthrough, expand **Try an example** and click **Explore the Atlas demo**. Expand a finding to inspect evidence, download the PDF, and ask “How many editors participated?” The expected answer cites S1 and says 40. Reopen reports from the sidebar. Chat messages last for the current Streamlit session.

## Free lookups

Click **India silver price** or type “present silver prize in India”. The app reads IBJA's dated Silver 999 national benchmark and converts the per-kilogram rate to grams. A prior trading date is labeled explicitly. Retail shops and digital silver providers may quote different prices.

For other questions, Quick search retrieves web excerpts and falls back to Wikipedia if needed. Results depend on the upstream search providers. Read the cited page for the publication date and details. A failed request clears the last displayed report.

## Research your own topic

Copy .env.example to .env in the same folder as app.py. Set OPENAI_API_KEY privately and choose an available chat model that supports JSON object responses. Restart Streamlit after editing the file. Select **Deep research** and enter “Research the impact of generative AI on the healthcare industry.” Narrower questions such as “What evidence links AI-assisted clinical note drafting to documentation time?” typically yield more comparable studies.

ChatGPT Plus and API billing are separate. Live runs use as many as five model requests with automatic SDK retries disabled, plus up to one for each follow-up. Cost depends on the model and token count. Demo makes no API or web requests. Keep .env private. Reports are scoped to their owner in both the UI and the API. Existing reports created before accounts were added stay in SQLite without an owner and are hidden from all accounts. Run on localhost.

## Workflow

| Stage | Output |
| --- | --- |
| Manager | Up to three short search queries |
| Research | Candidate web documents per query and retrieval warnings |
| Sources | Deduplicated references, venue and publication-type signals, filtering of records marked as retracted |
| Fact checker | Up to three claims judged against up to four bounded source excerpts, exact quotations and source IDs |
| Analysis | Per-claim comparison of supporting and disputing sources |
| Report | Evidence-limited conclusion and downloadable PDF with references |

LangGraph passes a typed state between these six sequential nodes. The manager and verifier call the model in live mode. Collection, source screening, comparison and report assembly use deterministic Python. If a provider fails, inspect the report warning. A completely failed retrieval stops the run.

### Reading verification results

Supported by retrieved evidence means at least one accepted supporting passage and no accepted disputing passage. Conflicting evidence means the collection contains both. Unsupported means the checker returned no usable evidence. Contradicted means only disputing evidence was accepted. Source IDs must exist and quotations must occur verbatim in their source passage. These checks establish traceability. A model can still mistake a quotation’s meaning, overlook counterevidence or compare unlike populations. Publication metadata supplies credibility cues, not a quality guarantee. The report preserves evidence for manual inspection.

For follow-ups, a TF-IDF vectorizer and an in-memory FAISS index rank passages from the selected report by lexical similarity. The live model selects answering passages from these candidates. Replies display the actual passages with source IDs. Vocabulary mismatches can reduce recall. Report data persists in database/history.sqlite3.

## FastAPI and tests

The dashboard calls the same Python workflow as the API, so a second server is optional. From the project directory:

~~~powershell
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
~~~

Visit http://127.0.0.1:8000/docs. Click Authorize and enter your local account credentials for HTTP Basic authentication. Try POST /reports with {"mode":"demo"}. Use the returned ID for GET /reports/{key}, GET /reports/{key}/pdf and POST /reports/{key}/questions. The question body is {"question":"How many editors participated?"}.

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
~~~

Tests cover demo workflow and verdicts, invalid citations, PDF response, SQLite history, source-grounded chat, Streamlit interaction and live orchestration with mocked providers. No paid model requests are required.

## Project layout

app.py is the Streamlit entry point. api.py exposes the FastAPI routes. config.py loads environment settings. agents/ contains the six workflow stages. workflow/graph.py wires them together. rag/ contains web loaders and per-report retrieval. database/ stores local research history. PDFs are generated on download. requirements.txt, .env.example and .gitignore are included for local setup and GitHub use.


## Pilot operations

The Windows setup binds to localhost. The local operator issues invitations with `python manage.py invite`. With MFA enabled, register first, run `python manage.py enroll-mfa USERNAME` on the host, and enter the displayed key in that user's authenticator over a private channel. Re-running enrollment rotates the key and invalidates API bearer tokens. Set REQUIRE_MFA=1 and restart both processes to require the second factor. Existing open UI sessions expire after 30 minutes of inactivity or eight hours in total. Suspend access with `python manage.py suspend USERNAME`; this revokes bearer tokens, blocks model reservations and invalidates UI access on its next interaction. Re-enable using the enable command. Restart the UI to immediately end open sessions during a factor reset or an MFA policy rollout.

Use `python manage.py audit` to inspect the latest 100 security and model-usage events. Events contain a timestamp, action and internal user ID. Report text and passwords are excluded from these events. DAILY_MODEL_CALLS defaults to 25 per user per UTC day and applies to every outbound model request, including follow-ups. WORKSPACE_DAILY_MODEL_CALLS also caps all accounts together (default 250). Failed attempts count. Each call requests at most 1,200 completion tokens. For a monetary ceiling configure the provider's own billing controls.

**Backup drill.** Create a snapshot with `python manage.py backup pilot-backup.db`. Restore to a new file with `python manage.py restore pilot-backup.db restored.db`. Both commands check SQLite integrity and refuse to overwrite a file. For real recovery, stop the services, retain the previous data directory, and start the app against the recovered database renamed history.sqlite3 in a fresh directory using IMPIREX_DATA_DIR. Backup files contain reports, password hashes, authenticator secrets and token digests. Restrict and encrypt the database and backups at the host layer. Schedule copies off-host and rehearse recovery on the target host.

**Single-host HTTPS deployment profile.** Set DOMAIN to your pilot hostname, point DNS at the host, and configure the model settings in .env. With Docker Compose installed, run `docker compose up -d --build`. The gateway needs inbound 80/443. Only the gateway publishes ports. The UI requires MFA in this profile. Use `docker compose exec studio python manage.py invite` and `docker compose exec studio python manage.py enroll-mfa USERNAME` for onboarding. Check health with `docker compose ps`. The profile includes a persistent volume, a non-root application process, TLS termination and a readiness probe. Validate certificate issuance, WebSocket reconnects, disk permissions, backups, monitoring, account revocation and expected concurrent load on your actual host before admitting sensitive data. This release was tested locally; the Compose profile requires deployment validation. Keep cloud provider keys out of the image.

**API sessions.** With MFA, send HTTP Basic credentials and the X-OTP header to POST /session over HTTPS (loopback for local development). Use its bearer token on report routes. DELETE /session revokes it. Tokens expire in 30 minutes. Basic auth on individual routes remains available to local accounts without a second factor when policy allows it.

## Research evaluation and interview walkthrough

Run `python evaluate.py` for eight frozen source-selection questions on four author-written summaries of NASA's Mercury, Venus, Mars and Neptune facts pages. This measures which source ranks first. The optional `python evaluate.py --live-model USERNAME` checks six labeled factual claims against the selected model and requires an API key and six available calls. Keep retrieval and model-verdict scores separate. For a company pilot, add independently labeled questions from the company's actual domain, including conflicts, missing evidence and stale data.

For a three-minute interview demo, sign in, open **Try an example** and run Atlas. Filter its evidence to **conflicting evidence** and show both cited passages. Download the PDF, reopen the report under your account, and explain how the API enforces the same owner check. Then show the measured retrieval result and the pending model evaluation. Use public topics for external providers until company data-sharing rules have been reviewed.

## Operating the single-host pilot

The HTTPS gateway routes the UI at / and FastAPI at /api/. Only the gateway publishes ports. Check /_stcore/health for the UI and /api/ready for database-backed readiness. The latter returns HTTP 503 for storage failure and rolls back its probe write. Configure an external uptime check for both paths. Alert the operator on repeated failures, low free disk space and missed backups. Linux Python 3.12 dependency versions used in the drill are constrained in the container build.

On the Compose host, run `bash ops/backup.sh /absolute/encrypted/backup-volume`. The script takes a consistent snapshot, exposes the completed file atomically and exits nonzero on failure. Schedule it through your host scheduler and copy the finished snapshot to a separate protected location. Assign a retention period and alert a named operator when a scheduled run fails. Storage of authenticator secrets requires the same access protection as the running database.

A restore into a new data directory invalidates saved bearer sessions and unused invitations while retaining accounts, MFA enrollment, usage and report ownership. An older snapshot can predate account suspensions or password/factor changes. Reconcile those changes with the operator's records before reopening traffic.

### Release acceptance

Run `python -m unittest discover -s tests -v`. With Caddy installed locally, run `python ops/release_drill.py --caddy /path/to/caddy --clients 10`. The drill launches disposable app processes over loopback, uses an isolated TLS authority and database, exercises concurrent authenticated demo reports, restarts against a recovered database, and validates report ownership and downloads. It does not contact an AI provider. ops/release-results.json records the measured run.

The included GitHub Actions workflow builds and starts the actual Compose services, checks trusted local HTTPS and protected routes, and runs the regression suite in the app image. Its result must be checked on the repository runner. Before using the company's real data, also validate the actual DNS hostname and public certificate, confirm off-host recovery and alert delivery, and load-test live queries at the company's expected traffic and provider quota.

## Groq and optional email sign-in

For Groq set OPENAI_API_KEY to your new private Groq key, OPENAI_BASE_URL to https://api.groq.com/openai/v1 and OPENAI_MODEL to openai/gpt-oss-20b. Use .env alongside app.py. Stop and restart both processes after editing it. Shell variables override .env. Run `python manage.py check-model` to verify credentials and model metadata without generating text. Deep research additionally requires chat access, provider quota and network availability. A Groq key paired with an OpenAI endpoint or gpt-4o-mini is rejected before sending it or reserving a model call.

To use email codes configure EMAIL_LOGIN=1 and the SMTP_HOST, SMTP_PORT (implicit TLS, normally 465), SMTP_FROM, SMTP_USER and SMTP_PASSWORD settings supplied by your email provider. Use an authorized sender. The real password and SMTP credentials belong only on the server. For existing accounts run `python manage.py link-email kalyani your-address@example.com` from the server terminal. New invited users enter an email at registration. Restart the services. In Sign in enter username and password, click **Send sign-in code by email**, check the inbox, enter the six digits and click **Sign in**. Codes last ten minutes, allow five guesses, and can be resent after a minute. Incorrect passwords do not trigger delivery. Email delivery may be delayed or filtered by spam controls.

The authenticator field uses a separate time-based code. The operator runs `python manage.py enroll-mfa USERNAME` once and privately supplies the setup secret to the intended user. Add that secret to the user's authenticator app using time-based mode. If REQUIRE_MFA=1 or a factor was previously enrolled, enter its current six digits as well. For API email login, POST /session/email-code with Basic credentials and then POST /session with those credentials, X-Email-Code and, if enrolled, X-OTP. Use the returned bearer token.

Turning on email login affects existing users. Link their addresses first and restart the UI; revoke existing API sessions at rollout if immediate reauthentication is required. Keep invitations and quota limits enabled during a public pilot. Review provider data handling, SMTP reliability and billing before admitting users.

## Share with LinkedIn visitors

The simplest public entry point is **public_demo.py**. Run it using the same virtual environment as app.py. It allows a visitor to search public sources, inspect a fictional research example, and download a PDF without credentials or model usage. It keeps results in the visitor's Streamlit session. Live source availability and host capacity affect how many people it can serve.

For a shareable demo, put the extracted project contents in a GitHub repository with public_demo.py and requirements.txt at its root. Exclude .env, backups, authenticator secrets and databases. Create a public app on Streamlit Community Cloud, choose that repository and branch, and enter public_demo.py as the main file. The generated streamlit.app address is the link to post. Open it in a signed-out browser to confirm it works. No SMTP or Groq key is required for this entry point.

For the full app with private histories and Deep research, deploy app.py on a persistent host. To enable self-service public signup configure PUBLIC_SIGNUP=1, EMAIL_LOGIN=1, REQUIRE_MFA=0 and the SMTP settings. Enrolled authenticator factors remain required on individual accounts. Visitors can request a signup code in the form, verify their inbox, and choose their own credentials. The operator does not send invitations. Signup codes are bound to the requesting session's challenge and email, expire in ten minutes, and allow five attempts. Default delivery caps are three per address and sixty per workspace per hour with a one-minute per-address cooldown. The existing per-account and workspace model quotas still apply.
