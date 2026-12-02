"""Clinic add-on: doctor login, patients, visit records, appointments, SMS."""
import hashlib
import os
import re
import secrets
import smtplib
import sqlite3
import time
from email.message import EmailMessage
from datetime import datetime

import requests
from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

DB = os.getenv("DATABASE_PATH", "practice.db")
APP_NAME = os.getenv("APP_NAME", "Clinic Manager")  # product name shown on the login page
bp = Blueprint("practice", __name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS doctors(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password TEXT, clinic TEXT);
CREATE TABLE IF NOT EXISTS patients(id INTEGER PRIMARY KEY, doctor_id INTEGER, name TEXT, phone TEXT,
  age INTEGER, gender TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY, patient_id INTEGER, visit_date TEXT,
  history TEXT, medicine TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS appointments(id INTEGER PRIMARY KEY, doctor_id INTEGER, patient_id INTEGER,
  starts_at TEXT, reason TEXT, status TEXT DEFAULT 'scheduled', sms_status TEXT);
CREATE TABLE IF NOT EXISTS resets(token_hash TEXT PRIMARY KEY, doctor_id INTEGER, created INTEGER, expires INTEGER);
"""


def init_db():
    c = sqlite3.connect(DB)
    c.executescript(SCHEMA)
    if "clinic" not in [r[1] for r in c.execute("PRAGMA table_info(doctors)")]:
        c.execute("ALTER TABLE doctors ADD COLUMN clinic TEXT")  # upgrade older databases
    c.commit()
    c.close()


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@bp.teardown_app_request
def _close(_):
    d = g.pop("db", None)
    if d:
        d.close()


def rows(sql, *args):
    return [dict(r) for r in db().execute(sql, args)]


def one(sql, *args):
    r = db().execute(sql, args).fetchone()
    return dict(r) if r else None


# ---------- SMS ----------
def send_sms(phone, text):
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        digits = os.getenv("COUNTRY_CODE", "91") + digits
    if len(digits) < 11:
        return "invalid number"
    sid, tok, frm = (os.getenv(k) for k in ("TWILIO_SID", "TWILIO_TOKEN", "TWILIO_FROM"))
    if not (sid and tok and frm):
        print(f"[SMS not sent, no provider configured] +{digits}: {text}")
        return "not configured"
    try:
        r = requests.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                          data={"To": "+" + digits, "From": frm, "Body": text}, auth=(sid, tok), timeout=15)
        return "sent" if r.ok else f"failed ({r.status_code})"
    except requests.RequestException:
        return "failed (network)"


def send_email(to, subject, body):
    host, user, pw = os.getenv("SMTP_HOST"), os.getenv("SMTP_USER"), os.getenv("SMTP_PASS")
    if not (host and user and pw):
        print(f"[Email not sent, no SMTP configured] To: {to}\n{subject}\n{body}\n")
        return "not configured"
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.getenv("SMTP_FROM", user), to
    msg.set_content(body)
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as s:
                s.login(user, pw)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as s:
                s.starttls()
                s.login(user, pw)
                s.send_message(msg)
        return "sent"
    except (smtplib.SMTPException, OSError) as e:
        print("Email failed:", e)
        return "failed"


# ---------- Auth ----------
OPEN = {"practice.login", "practice.register", "practice.forgot", "practice.reset", "health", "static"}


def login_guard():
    if request.endpoint in OPEN or session.get("doctor"):
        return None
    if request.path.startswith("/api/"):
        return jsonify(error="Please sign in."), 401
    return redirect(url_for("practice.login"))


def _can_register():
    return os.getenv("ALLOW_SIGNUP") == "1" or db().execute("SELECT COUNT(*) FROM doctors").fetchone()[0] == 0


def _auth_page(error=None, notice=None):
    return render_template("login.html", clinic=APP_NAME, error=error, notice=notice, can_register=_can_register())


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        d = one("SELECT * FROM doctors WHERE email=?", request.form.get("email", "").strip().lower())
        if d and check_password_hash(d["password"], request.form.get("password", "")):
            session.update(doctor=d["id"], name=d["name"])
            return redirect(url_for("practice.dashboard"))
        return _auth_page("Incorrect email or password.")
    return _auth_page(notice="Password updated. Please sign in." if request.args.get("done") else None)


@bp.route("/register", methods=["POST"])
def register():
    f = request.form
    name, email, pw = f.get("name", "").strip(), f.get("email", "").strip().lower(), f.get("password", "")
    clinic = f.get("clinic", "").strip()
    if not _can_register():
        return _auth_page("Sign-ups are closed. Ask the administrator for an account.")
    if not name or not clinic or "@" not in email or len(pw) < 8:
        return _auth_page("Enter your name, clinic name, a valid email and a password of 8+ characters.")
    if one("SELECT id FROM doctors WHERE email=?", email):
        return _auth_page("That email is already registered.")
    cur = db().execute("INSERT INTO doctors(name,email,password,clinic) VALUES(?,?,?,?)", (name, email, generate_password_hash(pw), clinic))
    db().commit()
    session.update(doctor=cur.lastrowid, name=name)
    return redirect(url_for("practice.dashboard"))


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    notice = None
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        d = one("SELECT id, name FROM doctors WHERE email=?", email)
        now = int(time.time())
        # Same reply whether or not the email exists; at most one link per minute per account
        if d and not one("SELECT 1 AS x FROM resets WHERE doctor_id=? AND created>?", d["id"], now - 60):
            token = secrets.token_urlsafe(32)
            db().execute("DELETE FROM resets WHERE doctor_id=? OR expires<?", (d["id"], now))
            db().execute("INSERT INTO resets VALUES(?,?,?,?)", (_hash(token), d["id"], now, now + 1800))
            db().commit()
            link = os.getenv("PUBLIC_URL", request.host_url).rstrip("/") + url_for("practice.reset", token=token)
            send_email(email, f"Reset your {APP_NAME} password",
                       f"Hello {d['name']},\n\nUse this link to choose a new password. It works once and expires in 30 minutes:\n{link}\n\n"
                       "If you did not ask for this, ignore this email. Your password has not changed.")
        notice = "If that email is registered, a reset link is on its way. Check your inbox and spam folder."
    return render_template("recover.html", clinic=APP_NAME, mode="forgot", title="Forgot your password?", notice=notice, error=None)


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    r = one("SELECT * FROM resets WHERE token_hash=? AND expires>?", _hash(token), int(time.time()))
    if not r:
        return render_template("recover.html", clinic=APP_NAME, mode="bad", title="Link expired", notice=None,
                               error="This reset link is invalid or has expired. Request a new one."), 400
    error = None
    if request.method == "POST":
        pw, again = request.form.get("password", ""), request.form.get("confirm", "")
        if len(pw) < 8:
            error = "Use a password of at least 8 characters."
        elif pw != again:
            error = "The two passwords do not match."
        else:
            db().execute("UPDATE doctors SET password=? WHERE id=?", (generate_password_hash(pw), r["doctor_id"]))
            db().execute("DELETE FROM resets WHERE doctor_id=?", (r["doctor_id"],))
            db().commit()
            return redirect(url_for("practice.login", done=1))
    return render_template("recover.html", clinic=APP_NAME, mode="reset", title="Choose a new password", notice=None, error=error)


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("practice.login"))


@bp.route("/")
@bp.route("/dashboard")
def dashboard():
    doctor, clinic = _doc()
    return render_template("dashboard.html", clinic=clinic, name=doctor)


# ---------- Patients ----------
def _me():
    return session["doctor"]


def _doc():
    d = one("SELECT name, clinic FROM doctors WHERE id=?", _me()) or abort(401)
    return d["name"], d["clinic"] or "My Clinic"


@bp.route("/api/me", methods=["GET", "PATCH"])
def me():
    if request.method == "PATCH":
        d = request.get_json(silent=True) or {}
        name, clinic = (d.get("name") or "").strip(), (d.get("clinic") or "").strip()
        if not name or not clinic:
            return jsonify(error="Doctor name and clinic name are required."), 400
        db().execute("UPDATE doctors SET name=?, clinic=? WHERE id=?", (name, clinic, _me()))
        db().commit()
        session["name"] = name
    name, clinic = _doc()
    return jsonify(name=name, clinic=clinic)


@bp.route("/api/me/password", methods=["POST"])
def change_password():
    d = request.get_json(silent=True) or {}
    row = one("SELECT password FROM doctors WHERE id=?", _me())
    if not check_password_hash(row["password"], d.get("current") or ""):
        return jsonify(error="Your current password is incorrect."), 400
    if len(d.get("new") or "") < 8:
        return jsonify(error="Use a new password of at least 8 characters."), 400
    db().execute("UPDATE doctors SET password=? WHERE id=?", (generate_password_hash(d["new"]), _me()))
    db().commit()
    return jsonify(ok=True)


def _own(pid):
    p = one("SELECT * FROM patients WHERE id=? AND doctor_id=?", pid, _me())
    return p or abort(404)


@bp.route("/api/patients", methods=["GET", "POST"])
def patients():
    if request.method == "GET":
        return jsonify(rows("""SELECT p.*, (SELECT MAX(visit_date) FROM records r WHERE r.patient_id=p.id) AS last_visit
                               FROM patients p WHERE doctor_id=? ORDER BY name COLLATE NOCASE""", _me()))
    d = request.get_json(silent=True) or {}
    if not (d.get("name") or "").strip() or not (d.get("phone") or "").strip():
        return jsonify(error="Name and mobile number are required."), 400
    cur = db().execute("INSERT INTO patients(doctor_id,name,phone,age,gender,notes) VALUES(?,?,?,?,?,?)",
                       (_me(), d["name"].strip(), d["phone"].strip(), d.get("age") or None, d.get("gender", ""), d.get("notes", "")))
    db().commit()
    return jsonify(id=cur.lastrowid), 201


@bp.route("/api/patients/<int:pid>", methods=["GET", "DELETE"])
def patient(pid):
    p = _own(pid)
    if request.method == "DELETE":
        for t in ("records", "appointments"):
            db().execute(f"DELETE FROM {t} WHERE patient_id=?", (pid,))
        db().execute("DELETE FROM patients WHERE id=?", (pid,))
        db().commit()
        return jsonify(ok=True)
    p["records"] = rows("SELECT * FROM records WHERE patient_id=? ORDER BY visit_date DESC, id DESC", pid)
    return jsonify(p)


@bp.route("/api/patients/<int:pid>/records", methods=["POST"])
def add_record(pid):
    _own(pid)
    d = request.get_json(silent=True) or {}
    if not (d.get("history") or "").strip() or not (d.get("medicine") or "").strip():
        return jsonify(error="Medical history and the medicine given are required."), 400
    db().execute("INSERT INTO records(patient_id,visit_date,history,medicine,notes) VALUES(?,?,?,?,?)",
                 (pid, d.get("visit_date") or datetime.now().strftime("%Y-%m-%d"), d["history"].strip(), d["medicine"].strip(), d.get("notes", "").strip()))
    db().commit()
    return jsonify(ok=True), 201


# ---------- Appointments ----------
def _when(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M").strftime("%a %d %b, %I:%M %p")


@bp.route("/api/appointments", methods=["GET", "POST"])
def appointments():
    if request.method == "GET":
        return jsonify(rows("""SELECT a.*, p.name AS patient_name FROM appointments a JOIN patients p ON p.id=a.patient_id
                               WHERE a.doctor_id=? ORDER BY a.starts_at""", _me()))
    d = request.get_json(silent=True) or {}
    try:
        when = _when(d["starts_at"])
        p = _own(int(d["patient_id"]))
    except (KeyError, ValueError, TypeError):
        return jsonify(error="Choose a patient and a valid date and time."), 400
    doctor, clinic = _doc()
    sms = send_sms(p["phone"], f"Hello {p['name']}, your appointment with {doctor} at {clinic} is confirmed for {when}. Please call us if you need to reschedule.")
    cur = db().execute("INSERT INTO appointments(doctor_id,patient_id,starts_at,reason,sms_status) VALUES(?,?,?,?,?)",
                       (_me(), p["id"], d["starts_at"], d.get("reason", "").strip(), sms))
    db().commit()
    return jsonify(id=cur.lastrowid, sms=sms), 201


@bp.route("/api/appointments/<int:aid>", methods=["PATCH"])
def appointment(aid):
    a = one("SELECT * FROM appointments WHERE id=? AND doctor_id=?", aid, _me()) or abort(404)
    status = (request.get_json(silent=True) or {}).get("status")
    if status not in ("scheduled", "completed", "cancelled"):
        return jsonify(error="Invalid status."), 400
    db().execute("UPDATE appointments SET status=? WHERE id=?", (status, aid))
    db().commit()
    sms = None
    if status == "cancelled":
        p = _own(a["patient_id"])
        sms = send_sms(p["phone"], f"Hello {p['name']}, your appointment on {_when(a['starts_at'])} at {_doc()[1]} has been cancelled. Please call us to rebook.")
    return jsonify(ok=True, sms=sms)
