"""Run before deploying:  python preflight.py
Checks files, secrets, packages and API keys. Never prints secret values."""
import importlib
import os
import sys

from dotenv import dotenv_values

ok = warn = bad = 0


def say(kind, msg):
    global ok, warn, bad
    ok, warn, bad = ok + (kind == "PASS"), warn + (kind == "WARN"), bad + (kind == "FAIL")
    print(f"[{kind}] {msg}")


def read(p):
    return open(p, encoding="utf-8", errors="ignore").read() if os.path.exists(p) else ""


# 1. Required files
for f in ["app.py", "rag.py", "retriever.py", "search_utils.py", "loader.py", "practice.py", "requirements.txt",
          "templates/index.html", "templates/login.html", "templates/dashboard.html",
          "static/js/app.js", "static/css/style.css", "static/css/dashboard.css"]:
    say("PASS" if os.path.exists(f) else "FAIL", f"file {f}" + ("" if os.path.exists(f) else " is missing"))

# 2. app.py wiring
a = read("app.py")
for needle, label in [("register_blueprint(bp)", "registers the clinic add-on"), ("before_request(login_guard)", "turns on the login guard"),
                      ("secret_key", "sets app.secret_key"), ("init_db()", "calls init_db()")]:
    say("PASS" if needle in a else "FAIL", f"app.py {label}")
say("FAIL" if '@app.route("/")' in a else "PASS", 'app.py no longer serves the chatbot at "/"')
say("PASS" if '"/chat"' in a else "FAIL", 'app.py serves the chatbot at "/chat" (change @app.route("/") to "/chat")')

# 3. requirements
req = read("requirements.txt").lower()
for pkg in ["flask", "gunicorn", "faiss-cpu", "sentence-transformers", "groq", "python-dotenv", "docx2txt", "requests"]:
    say("PASS" if pkg in req else "FAIL", f"requirements.txt lists {pkg}")
say("PASS" if "numpy<2" in req.replace(" ", "") else "WARN", "numpy<2 is pinned (faiss-cpu 1.8 can crash with numpy 2)")

# 4. Installed packages
for mod in ["flask", "gunicorn", "faiss", "sentence_transformers", "groq", "docx2txt", "langchain_community"]:
    try:
        importlib.import_module(mod)
    except Exception as e:
        say("FAIL", f"cannot import {mod}: {type(e).__name__}")

# 5. Secrets
env = dotenv_values(".env")
say("PASS" if env.get("GROQ_API_KEY") else "FAIL", "GROQ_API_KEY is set in .env")
sk = env.get("SECRET_KEY") or ""
say("PASS" if len(sk) >= 24 and "change" not in sk.lower() else "FAIL", "SECRET_KEY is set, long and random (else logins can be forged)")
tw = [env.get(k) for k in ("TWILIO_SID", "TWILIO_TOKEN", "TWILIO_FROM")]
say("PASS" if all(tw) else "WARN", "Twilio keys set" if all(tw) else "Twilio keys not set: SMS will only be logged, not sent")

# 6. Git safety
gi = read(".gitignore")
for item in [".env", "practice.db", "venv"]:
    say("PASS" if item in gi else "FAIL", f".gitignore excludes {item}" + ("" if item in gi else " (patient data/secrets could be published)"))

# 7. Index and large files
for f in ["vectorstore/index.faiss", "vectorstore/index.pkl"]:
    say("PASS" if os.path.exists(f) else "FAIL", f"{f} exists (the deployed app needs a built index)")
big = []
for root, dirs, files in os.walk("."):
    dirs[:] = [d for d in dirs if d not in ("venv", ".venv", ".git", "__pycache__", "node_modules")]
    for fn in files:
        p = os.path.join(root, fn)
        if os.path.getsize(p) > 10 * 1024 * 1024:
            big.append((p, os.path.getsize(p) // 1024 // 1024))
for p, mb in big:
    say("WARN", f"{p} is {mb} MB: Hugging Face rejects git files over 10 MB without Git LFS; GitHub rejects over 100 MB")

# 8. Live key checks
try:
    from groq import Groq
    n = len(Groq(api_key=env.get("GROQ_API_KEY")).models.list().data)
    say("PASS", f"Groq key works ({n} models available)")
except Exception as e:
    say("FAIL", f"Groq key check failed: {str(e)[:90]}")
if all(tw):
    try:
        import requests
        r = requests.get(f"https://api.twilio.com/2010-04-01/Accounts/{tw[0]}.json", auth=(tw[0], tw[1]), timeout=15)
        say("PASS" if r.ok else "FAIL", "Twilio credentials accepted" if r.ok else f"Twilio credentials rejected (HTTP {r.status_code})")
    except Exception as e:
        say("WARN", f"could not reach Twilio: {type(e).__name__}")

print(f"\n{ok} passed, {warn} warnings, {bad} failed")
sys.exit(1 if bad else 0)