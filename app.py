import os
import sys
import threading

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=True)

from practice import bp, init_db, login_guard

# Always read .env from this file's folder, and let it override empty system variables
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=True)

DATA_DIR = "data"
ALLOWED = (".pdf", ".txt", ".md", ".docx")
MAX_MB = int(os.getenv("MAX_UPLOAD_MB", "200"))  # change in .env if you need more
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")  # if set, uploads/deletes require it

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or "dev-only-change-me"
if not os.getenv("SECRET_KEY"):
    print("WARNING: SECRET_KEY is not set in .env. Logins are NOT secure until you set it.")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")
app.register_blueprint(bp)          # login, dashboard, patients, appointments
app.before_request(login_guard)     # everything else requires a signed-in doctor
init_db()
app.config["MAX_CONTENT_LENGTH"] = MAX_MB * 1024 * 1024  # per upload request


def _load_store():
    import retriever as store   # loads the index and embedding model
    return store


def _warm_up():
    try:
        _load_store()
        print("Search index ready")
    except Exception as e:
        print(f"Warm-up failed: {e}")


# Load the model in the background so the first question isn't slow
threading.Thread(target=_warm_up, daemon=True).start()


def _authorized():
    return not ADMIN_TOKEN or request.headers.get("X-Admin-Token") == ADMIN_TOKEN


@app.errorhandler(RequestEntityTooLarge)
def too_large(_):
    return jsonify({"error": f"Upload too large. The limit is {MAX_MB} MB per upload."}), 413


@app.route("/chat")
def chat():
    return render_template("index.html")


@app.route("/api/ask", methods=["POST"])
def api_ask():
    question = ((request.get_json(silent=True) or {}).get("question") or "").strip()
    if not question:
        return jsonify({"error": "Question cannot be empty"}), 400

    try:
        from rag import ask_question
        answer, docs = ask_question(question)
    except Exception as e:
        return jsonify({"error": f"Error processing question: {e}"}), 500

    sources, seen = [], set()
    for doc in docs:
        key = (doc.metadata.get("source", "Unknown"), doc.metadata.get("page", "Unknown"))
        if key not in seen:
            seen.add(key)
            sources.append({"source": key[0], "page": str(key[1])})

    return jsonify({"answer": answer, "sources": sources, "status": "success"})


@app.route("/api/documents")
def api_documents():
    try:
        return jsonify({"documents": _load_store().list_documents(), "max_mb": MAX_MB})
    except Exception as e:
        return jsonify({"error": str(e), "documents": []}), 500


@app.route("/api/upload", methods=["POST"])
def api_upload():
    if not _authorized():
        return jsonify({"error": "Wrong or missing admin password."}), 401

    files = request.files.getlist("files")
    if not files:
        return jsonify({"error": "No files received."}), 400

    store = _load_store()
    os.makedirs(DATA_DIR, exist_ok=True)
    results = []

    for f in files:
        name = secure_filename(f.filename or "")
        if not name or not name.lower().endswith(ALLOWED):
            results.append({"name": f.filename, "ok": False,
                            "error": "Unsupported type (use PDF, DOCX, TXT or MD)."})
            continue

        path = os.path.join(DATA_DIR, name)
        f.save(path)
        try:
            pages, chunks = store.add_file(path)
            results.append({"name": name, "ok": True, "pages": pages, "chunks": chunks})
        except Exception as e:
            if os.path.exists(path):
                os.remove(path)
            results.append({"name": name, "ok": False, "error": str(e)})

    return jsonify({"results": results, "documents": store.list_documents()})


@app.route("/api/documents/<path:filename>", methods=["DELETE"])
def api_delete(filename):
    if not _authorized():
        return jsonify({"error": "Wrong or missing admin password."}), 401
    store = _load_store()
    store.remove_file(secure_filename(filename))
    return jsonify({"documents": store.list_documents()})


@app.route("/health")
def health():
    return jsonify({"status": "healthy", "index_loaded": "retriever" in sys.modules})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=False)