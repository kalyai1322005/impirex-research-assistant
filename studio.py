from html import escape
import time
import os
import streamlit as st
from database.accounts import register, authenticate, theme, enabled, request_email
from database.mail import mail_enabled
from database import signup

LOGO = '<div class="word"><i>✳</i> ImpireX</div>'
ART = '<div class="sculpt" aria-hidden="true">' + ''.join(f'<i style="--i:{i}"></i>' for i in range(16)) + '</div>'


def style(dark):
    palette = ("#10151c","#19212b","#24303d","#34424f","#f3f4ec","#b7c5ce","#ddf78d","#18221e","#afd88c") if dark else (
        "#f3f4ee","#ffffff","#e9ede2","#d0d6ca","#1d2927","#4c5d57","#244c42","#fff","#cbdfad")
    variables = ";".join(f"--{key}:{value}" for key,value in zip("bg paper soft line fg dim accent ink leaf".split(), palette))
    st.markdown("<style>:root{"+variables+"}"+"""
    [data-testid="stAppViewContainer"],.stApp,[data-testid="stBottom"],[data-testid="stBottom"]>div{background:var(--bg)!important;color:var(--fg)}
    [data-testid="stHeader"]{background:transparent;height:2rem}
    .block-container{max-width:1150px;padding:2.4rem clamp(1.2rem,4vw,3.5rem) 5rem}
    [data-testid="stSidebar"]{background:var(--soft);border-right:1px solid var(--line)}
    [data-testid="stSidebar"] [data-testid="stSidebarUserContent"]{padding-top:2rem}
    h1,h2,h3,h4,[data-testid="stWidgetLabel"] p,.stMarkdown p,[data-testid="stMetricValue"],[data-testid="stExpander"] summary{color:var(--fg)}
    .stCaption p,[data-testid="stCaptionContainer"] p{color:var(--dim)!important}
    [data-testid="stForm"],[data-testid="stMetric"]{background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:22px}
    div[data-baseweb="input"],div[data-baseweb="base-input"],div[data-baseweb="select"]>div,[data-testid="stChatInput"],[data-baseweb="popover"] ul{background:var(--soft)!important;color:var(--fg)!important}
    input,textarea,[data-baseweb="select"] span{color:var(--fg)!important;-webkit-text-fill-color:var(--fg)}
    input::placeholder,textarea::placeholder{color:var(--dim)!important;-webkit-text-fill-color:var(--dim)}
    button[kind="secondary"],a[kind="secondary"]{background:var(--paper);color:var(--fg);border:1px solid var(--line);border-radius:12px}
    button[kind="primary"],button[kind="primaryFormSubmit"]{background:var(--accent);border:0;border-radius:10px;color:var(--ink)}
    button[kind="primary"] p,button[kind="primaryFormSubmit"] p{color:var(--ink)}
    .word{display:flex;align-items:center;gap:10px;font:700 26px/1.2 'DM Sans',sans-serif;letter-spacing:-1.4px;color:var(--fg);margin-bottom:1.3rem}
    .word i{font:normal 35px/1 Georgia;color:var(--accent)}
    .cover{background:#203c34;color:#f4f7e9;position:relative;isolation:isolate;overflow:hidden;border-radius:24px;padding:36px clamp(24px,4vw,50px);min-height:205px;margin:.1rem 0 .8rem;display:flex;align-items:center}
    .cover h1{color:#f6f6e9;line-height:1.04;font:500 clamp(42px,5vw,72px)/1.02 Georgia,serif;letter-spacing:-.055em;padding:0}
    .cover p{font-size:15px!important;color:#d9e5d4!important;max-width:58%;margin:.8rem 0 0}
    .cover .sculpt{position:absolute;right:5%;top:50%;width:25%;height:80%;transform:translateY(-50%) rotate(-19deg);z-index:-1}
    .sculpt i{position:absolute;inset:15% 7%;border:2px solid #cef6a3;border-radius:50%;transform:rotate(calc(var(--i)*9deg)) scaleX(.66);box-shadow:0 0 12px #c3ed9240}
    .account{color:var(--dim);font-size:.86rem;margin:3px 0 12px}
    @media(max-width:640px){.block-container{padding-top:3rem}.cover{min-height:150px}.cover p{max-width:75%}.cover .sculpt{right:-6%;opacity:.52}}
    </style>""", unsafe_allow_html=True)


def cover(title, subtitle):
    st.markdown(f'<section class="cover"><div><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>{ART}</section>', unsafe_allow_html=True)


def controls():
    label = "☀  Light mode" if st.session_state.get("dark") else "☾  Dark mode"
    if st.button(label, use_container_width=True):
        dark = not st.session_state.get("dark", False)
        st.session_state.dark = dark
        if "owner" in st.session_state:
            theme(st.session_state.owner, dark)
        st.rerun()


def gate():
    style(st.session_state.get("dark", False))
    if "owner" in st.session_state:
        now = time.time()
        if enabled(st.session_state.owner) and now - st.session_state.get("last_active", 0) < 1800 and now - st.session_state.get("signed_in", 0) < 28800:
            st.session_state.last_active = now
            return
        st.session_state.clear()
        st.info("Your session expired. Sign in to continue.")
    left, right = st.columns([4,1])
    left.markdown(LOGO, unsafe_allow_html=True)
    with right:
        controls()
    cover("Research studio", "Sign in to explore a question and keep your research in one place.")
    _, center, _ = st.columns([1,4,1])
    with center:
        action = st.radio("Account access", ["Sign in", "Create account"], horizontal=True, label_visibility="collapsed")
        with st.form("credentials_" + action):
            st.subheader(action)
            username = st.text_input("Username", max_chars=40)
            password = st.text_input("Password", type="password", max_chars=128, help="Choose at least 12 characters when creating an account.")
            email = email_code = ""
            send = False
            signup_send = False
            invite = ""
            otp = ""
            if action == "Create account":
                if mail_enabled():
                    email = st.text_input("Email address", max_chars=254)
                if signup.available():
                    signup_send = st.form_submit_button("Email me a signup code")
                    email_code = st.text_input("Signup code from your inbox",max_chars=6)
                else:
                    invite = st.text_input("Invitation code", type="password", help="Ask the workspace owner for a one-time invitation.")
            else:
                if mail_enabled():
                    send = st.form_submit_button("Send sign-in code by email")
                    email_code = st.text_input("Code from your email", max_chars=6)
                otp = st.text_input("Authenticator app code (if enrolled)", max_chars=6, help="Enter the current six digits from the authenticator app you enrolled with your administrator.")
            submitted = st.form_submit_button(action, type="primary", use_container_width=True)
        if signup_send:
            try:
                st.session_state.signup_token = signup.request_signup(email)
                st.info("Check your inbox, enter the six digits here and click Create account.")
            except ValueError as exc:
                st.error(str(exc))
        elif send:
            try:
                request_email(username,password)
                st.info("If the credentials match an enrolled account, check your inbox and spam folder. Enter the code within 10 minutes.")
            except ValueError as exc:
                st.error(str(exc))
        elif submitted:
            try:
                if action=="Create account" and signup.available():
                    invite = signup.prove(st.session_state.get("signup_token",""),email,email_code)
                user = register(username,password,invite,email) if action=="Create account" else authenticate(username,password,otp,email_code)
                if action=="Create account" and os.getenv("REQUIRE_MFA")=="1":
                    st.success("Account created. Ask the administrator to enroll your authenticator, then select Sign in.")
                elif action=="Create account" and mail_enabled():
                    st.success("Account created. Select Sign in, enter your username and password, then choose Send sign-in code by email.")
                elif user is None:
                    st.error("Sign-in failed. Check your username, password and any required codes. After five failed attempts, wait five minutes.")
                else:
                    dark = st.session_state.get("dark", False) if action=="Create account" else bool(user[2])
                    if action=="Create account":
                        theme(user[0], dark)
                    st.session_state.clear()
                    st.session_state.update(owner=user[0], username=user[1], dark=dark, signed_in=time.time(), last_active=time.time())
                    st.rerun()
            except ValueError as exc:
                st.error(str(exc))
    st.stop()
