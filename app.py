"""
ID Management System — Flask Application
Python 3.14 Compatible

Systems: WindChill, Box, PMS, Administrator(MES), Office Account(MES),
         Production(MES), Administrator(PMS), SAP APO, SAP BW, SAP S4,
         R3D, GMMS(Admin), GMMS, Workflow
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import os
import re
import secrets
from datetime import datetime, timezone
from functools import wraps
from typing import Any

import pandas as pd
import psycopg
from flask import (Flask, Response, flash, jsonify, redirect,
                   render_template, request, send_file, session, url_for)
from psycopg.rows import dict_row
from werkzeug.utils import secure_filename

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
UPLOAD_DIR   = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── App ────────────────────────────────────────────────────────────────────────
app = Flask(__name__, template_folder=TEMPLATE_DIR)
app.secret_key = "idm-secret-key-change-in-production-2024"
ALLOWED_EXTENSIONS: frozenset[str] = frozenset({"xlsx", "xls", "csv"})
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR

# ── DB Config ──────────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host":     os.environ.get("DB_HOST", "192.168.1.62"),        # uses Render's DB_HOST
    "port":     int(os.environ.get("DB_PORT", 5432)),          # uses Render's DB_PORT
    "dbname":   os.environ.get("DB_NAME", "id_management_db"), # uses Render's DB_NAME
    "user":     os.environ.get("DB_USER", "postgres"),         # uses Render's DB_USER
    "password": os.environ.get("DB_PASSWORD", "123456"), # uses Render's DB_PASSWORD
}

# ── Systems ────────────────────────────────────────────────────────────────────
# Full display names (used in DB, UI, dropdowns)
SYSTEMS: list[str] = [
    "WindChill",
    "Box",
    "PMS",
    "Administrator(MES)",
    "Office Account(MES)",
    "Production(MES)",
    "Administrator(PMS)",
    "SAP APO",
    "SAP BW",
    "SAP S4",
    "R3D",
    "GMMS(Admin)",
    "GMMS",
    "Workflow",
]

# Safe slug for each system — used as CSV column headers and HTML form field names
# Must be lowercase, no spaces/parens. Used ONLY for import/export column names.
SYSTEM_SLUGS: dict[str, str] = {
    "WindChill":          "windchill",
    "Box":                "box",
    "PMS":                "pms",
    "Administrator(MES)": "admin_mes",
    "Office Account(MES)":"office_mes",
    "Production(MES)":    "production_mes",
    "Administrator(PMS)": "admin_pms",
    "SAP APO":            "sap_apo",
    "SAP BW":             "sap_bw",
    "SAP S4":             "sap_s4",
    "R3D":                "r3d",
    "GMMS(Admin)":        "gmms_admin",
    "GMMS":               "gmms",
    "Workflow":           "workflow",
}

# Reverse mapping: slug → system name (for upload parsing)
SLUG_TO_SYSTEM: dict[str, str] = {v: k for k, v in SYSTEM_SLUGS.items()}

# Colors & icons per system
SYSTEM_COLORS: dict[str, str] = {
    "WindChill":          "#7c3aed",
    "Box":                "#0061d5",
    "PMS":                "#e67e22",
    "Administrator(MES)": "#16a34a",
    "Office Account(MES)":"#059669",
    "Production(MES)":    "#0d9488",
    "Administrator(PMS)": "#d97706",
    "SAP APO":            "#0070f3",
    "SAP BW":             "#1d4ed8",
    "SAP S4":             "#2563eb",
    "R3D":                "#dc2626",
    "GMMS(Admin)":        "#7e22ce",
    "GMMS":               "#9333ea",
    "Workflow":           "#0891b2",
}

SYSTEM_ICONS: dict[str, str] = {
    "WindChill":          "fa-wind",
    "Box":                "fa-box",
    "PMS":                "fa-chart-line",
    "Administrator(MES)": "fa-industry",
    "Office Account(MES)":"fa-briefcase",
    "Production(MES)":    "fa-gears",
    "Administrator(PMS)": "fa-chart-bar",
    "SAP APO":            "fa-database",
    "SAP BW":             "fa-chart-pie",
    "SAP S4":             "fa-server",
    "R3D":                "fa-cube",
    "GMMS(Admin)":        "fa-shield-halved",
    "GMMS":               "fa-layer-group",
    "Workflow":           "fa-diagram-project",
}


# ── Password Hashing ───────────────────────────────────────────────────────────
def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    key  = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260_000)
    return f"pbkdf2:sha256:{salt}:{key.hex()}"

def verify_password(stored_hash: str, password: str) -> bool:
    if not stored_hash:
        return False
    if stored_hash.startswith("pbkdf2:sha256:"):
        try:
            _, _, salt, key_hex = stored_hash.split(":")
            expected = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260_000)
            return hmac.compare_digest(expected, bytes.fromhex(key_hex))
        except Exception:
            return False
    return hmac.compare_digest(stored_hash, hashlib.sha256(password.encode()).hexdigest())


# ── Helpers ────────────────────────────────────────────────────────────────────
def get_db() -> psycopg.Connection:
    return psycopg.connect(**DB_CONFIG, row_factory=dict_row)

def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

def system_color(system: str) -> str:
    return SYSTEM_COLORS.get(system, "#888888")

def system_icon(system: str) -> str:
    return SYSTEM_ICONS.get(system, "fa-server")

def get_settings() -> dict:
    defaults = {
        "app_name":       "IDM System",
        "app_tagline":    "Identity Management Platform",
        "accent_color":   "#00c2ff",
        "primary_color":  "#0f4c81",
        "logo_icon":      "fa-id-card",
        "date_format":    "%b %d, %Y",
        "items_per_page": "20",
        "company_name":   "Company",
        "theme_mode":     "dark",
    }
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT key, value FROM app_settings")
            rows = cur.fetchall()
            return {**defaults, **{r["key"]: r["value"] for r in rows}}
    except Exception:
        return defaults

def log_activity(action: str, table_name: str = "",
                 record_id: int | None = None, details: str = "") -> None:
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_log (admin_id, action, table_name, record_id, details)"
                " VALUES (%s,%s,%s,%s,%s)",
                (session.get("admin_id"), action, table_name, record_id, details))
            conn.commit()
    except Exception:
        pass

def get_notif_count() -> int:
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM audit_log"
                " WHERE created_at > NOW() - INTERVAL '24 hours' AND admin_id != %s",
                (session.get("admin_id", 0),))
            row = cur.fetchone()
            return row["cnt"] if row else 0
    except Exception:
        return 0


# ── Decorators ─────────────────────────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if "admin_id" not in session:
            return redirect(url_for("login"))
        return f(*a, **kw)
    return dec

def superadmin_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if "admin_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "superadmin":
            flash("Access denied. Superadmin privileges required.", "error")
            return redirect(url_for("dashboard"))
        return f(*a, **kw)
    return dec

@app.context_processor
def inject_globals():
    notif    = get_notif_count() if "admin_id" in session else 0
    settings = get_settings()
    sys_counts: dict[str, int] = {}
    if "admin_id" in session:
        try:
            with get_db() as conn, conn.cursor() as cur:
                for s in SYSTEMS:
                    cur.execute("SELECT COUNT(*) AS cnt FROM user_ids WHERE system=%s AND is_active=TRUE", (s,))
                    sys_counts[s] = (cur.fetchone() or {}).get("cnt", 0)
        except Exception:
            sys_counts = {s: 0 for s in SYSTEMS}
    return dict(notif_count=notif, session=session,
                settings=settings, SYSTEMS=SYSTEMS,
                SYSTEM_COLORS=SYSTEM_COLORS, SYSTEM_ICONS=SYSTEM_ICONS,
                SYSTEM_SLUGS=SYSTEM_SLUGS,
                now_utc=now_utc, sys_counts=sys_counts)


# ── Auth ───────────────────────────────────────────────────────────────────────
@app.route("/", methods=["GET", "POST"])
def login():
    if "admin_id" in session:
        return redirect(url_for("dashboard"))
    settings = get_settings()
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        try:
            with get_db() as conn, conn.cursor() as cur:
                cur.execute("SELECT * FROM admins WHERE username=%s AND is_active=TRUE", (username,))
                admin: dict[str, Any] | None = cur.fetchone()
            if admin and verify_password(admin["password_hash"], password):
                if not admin["password_hash"].startswith("pbkdf2:sha256:"):
                    with get_db() as conn, conn.cursor() as cur:
                        cur.execute("UPDATE admins SET password_hash=%s WHERE id=%s",
                                    (hash_password(password), admin["id"]))
                        conn.commit()
                session.update({
                    "admin_id":         admin["id"],
                    "admin_name":       admin["full_name"],
                    "username":         admin["username"],
                    "role":             admin["role"],
                    "show_login_toast": True,
                })
                with get_db() as conn, conn.cursor() as cur:
                    cur.execute("UPDATE admins SET last_login=%s WHERE id=%s", (now_utc(), admin["id"]))
                    conn.commit()
                log_activity("LOGIN", "admins", admin["id"], f"'{username}' signed in")
                return redirect(url_for("dashboard"))
            else:
                flash("Invalid credentials. Please try again.", "error")
        except Exception as exc:
            flash(f"Database error: {exc}", "error")
    return render_template("login.html", settings=settings)


@app.route("/logout")
def logout():
    admin_name = session.get("username", "Unknown")
    log_activity("LOGOUT", "admins", session.get("admin_id"), f"'{admin_name}' signed out")
    session.clear()
    flash("You have been signed out successfully. See you soon!", "info")
    return redirect(url_for("login"))


# ── Dashboard ──────────────────────────────────────────────────────────────────
@app.route("/dashboard")
@login_required
def dashboard():
    show_login = session.pop("show_login_toast", False)
    try:
        with get_db() as conn, conn.cursor() as cur:
            stats: dict[str, int] = {}
            for s in SYSTEMS:
                cur.execute("SELECT COUNT(*) AS cnt FROM user_ids WHERE system=%s AND is_active=TRUE", (s,))
                stats[s] = (cur.fetchone() or {}).get("cnt", 0)
            cur.execute("SELECT COUNT(*) AS cnt FROM user_ids WHERE is_active=TRUE")
            stats["total"] = (cur.fetchone() or {}).get("cnt", 0)
            cur.execute("""
                SELECT u.full_name, u.global_id, ui.system, ui.system_id, ui.created_at
                FROM user_ids ui JOIN users u ON ui.user_id=u.id
                ORDER BY ui.created_at DESC LIMIT 8""")
            recent = cur.fetchall()
            cur.execute("""
                SELECT al.action, al.details, al.created_at, a.full_name AS admin_name
                FROM audit_log al LEFT JOIN admins a ON al.admin_id=a.id
                ORDER BY al.created_at DESC LIMIT 6""")
            activity = cur.fetchall()
        return render_template("dashboard.html", stats=stats, recent=recent,
                               activity=activity, show_login_toast=show_login)
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return render_template("dashboard.html", stats={}, recent=[],
                               activity=[], show_login_toast=show_login)


# ── Admin Management ───────────────────────────────────────────────────────────
@app.route("/admins")
@superadmin_required
def admin_list():
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM admins ORDER BY created_at DESC")
            admins = cur.fetchall()
        return render_template("admin_list.html", admins=admins)
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return render_template("admin_list.html", admins=[])


@app.route("/admins/create", methods=["GET", "POST"])
@superadmin_required
def create_admin():
    if request.method == "POST":
        username  = request.form["username"].strip()
        password  = request.form["password"]
        confirm   = request.form["confirm_password"]
        full_name = request.form["full_name"].strip()
        email     = request.form["email"].strip()
        role      = request.form["role"]
        errors = []
        if password != confirm: errors.append("Passwords do not match.")
        if len(password) < 8:   errors.append("Password must be at least 8 characters.")
        if not username:        errors.append("Username is required.")
        for e in errors: flash(e, "error")
        if errors:
            return render_template("create_admin.html")
        try:
            with get_db() as conn, conn.cursor() as cur:
                cur.execute("SELECT id FROM admins WHERE username=%s", (username,))
                if cur.fetchone():
                    flash(f"Username '{username}' already exists.", "error")
                    return render_template("create_admin.html")
                cur.execute("""
                    INSERT INTO admins (username, password_hash, full_name, email, role)
                    VALUES (%s,%s,%s,%s,%s) RETURNING id
                """, (username, hash_password(password), full_name, email, role))
                new_id = cur.fetchone()["id"]
                conn.commit()
            log_activity("CREATE_ADMIN", "admins", new_id, f"Created '{username}' role '{role}'")
            flash(f"Admin account '{username}' created successfully!", "success")
            return redirect(url_for("admin_list"))
        except Exception as exc:
            flash(f"Error: {exc}", "error")
    return render_template("create_admin.html")


@app.route("/admins/<int:admin_id>/toggle", methods=["POST"])
@superadmin_required
def toggle_admin(admin_id: int):
    if admin_id == session["admin_id"]:
        flash("You cannot deactivate your own account.", "error")
        return redirect(url_for("admin_list"))
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT is_active, username FROM admins WHERE id=%s", (admin_id,))
            adm = cur.fetchone()
            new_status = not adm["is_active"]
            cur.execute("UPDATE admins SET is_active=%s WHERE id=%s", (new_status, admin_id))
            conn.commit()
        word = "activated" if new_status else "deactivated"
        log_activity("TOGGLE_ADMIN", "admins", admin_id, f"Admin '{adm['username']}' {word}")
        flash(f"Admin '{adm['username']}' {word} successfully.", "success")
    except Exception as exc:
        flash(f"Error: {exc}", "error")
    return redirect(url_for("admin_list"))


@app.route("/admins/<int:admin_id>/delete", methods=["POST"])
@superadmin_required
def delete_admin(admin_id: int):
    if admin_id == session["admin_id"]:
        flash("You cannot delete your own account.", "error")
        return redirect(url_for("admin_list"))
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT username FROM admins WHERE id=%s", (admin_id,))
            adm = cur.fetchone()
            cur.execute("UPDATE user_ids SET created_by=NULL WHERE created_by=%s", (admin_id,))
            cur.execute("UPDATE audit_log SET admin_id=NULL WHERE admin_id=%s", (admin_id,))
            cur.execute("DELETE FROM admins WHERE id=%s", (admin_id,))
            conn.commit()
        log_activity("DELETE_ADMIN", "admins", admin_id, f"Deleted admin '{adm['username']}'")
        flash(f"Admin '{adm['username']}' permanently deleted.", "success")
    except Exception as exc:
        flash(f"Error: {exc}", "error")
    return redirect(url_for("admin_list"))


@app.route("/admins/<int:admin_id>/reset-password", methods=["GET", "POST"])
@login_required
def reset_admin_password(admin_id: int):
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT id, username, full_name, role FROM admins WHERE id=%s", (admin_id,))
            target = cur.fetchone()
        if not target:
            flash("Admin not found.", "error")
            return redirect(url_for("admin_list"))
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return redirect(url_for("admin_list"))
    if admin_id == session["admin_id"]:
        flash("To change your own password, use the My Profile page.", "warning")
        return redirect(url_for("profile"))
    if target["role"] == "superadmin" and session.get("role") != "superadmin":
        flash("Only superadmins can reset another superadmin's password.", "error")
        return redirect(url_for("admin_list"))
    if request.method == "POST":
        new_pw  = request.form["new_password"]
        confirm = request.form["confirm_password"]
        if len(new_pw) < 8:
            flash("Password must be at least 8 characters.", "error")
            return render_template("reset_password.html", target=target)
        if new_pw != confirm:
            flash("Passwords do not match.", "error")
            return render_template("reset_password.html", target=target)
        try:
            with get_db() as conn, conn.cursor() as cur:
                cur.execute("UPDATE admins SET password_hash=%s WHERE id=%s", (hash_password(new_pw), admin_id))
                conn.commit()
            log_activity("RESET_PASSWORD", "admins", admin_id,
                         f"Password reset for '{target['username']}' by '{session.get('username')}'")
            flash(f"Password for '{target['username']}' reset successfully.", "success")
            return redirect(url_for("admin_list"))
        except Exception as exc:
            flash(f"Error: {exc}", "error")
    return render_template("reset_password.html", target=target)


# ── Profile ────────────────────────────────────────────────────────────────────
@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM admins WHERE id=%s", (session["admin_id"],))
            admin = cur.fetchone()
        if request.method == "POST":
            action = request.form.get("action")
            if action == "update_info":
                full_name = request.form["full_name"].strip()
                email     = request.form["email"].strip()
                with get_db() as conn, conn.cursor() as cur:
                    cur.execute("UPDATE admins SET full_name=%s, email=%s WHERE id=%s",
                                (full_name, email, session["admin_id"]))
                    conn.commit()
                session["admin_name"] = full_name
                log_activity("UPDATE_PROFILE", "admins", session["admin_id"], "Profile updated")
                flash("Profile updated successfully.", "success")
            elif action == "change_password":
                current = request.form["current_password"]
                new_pw  = request.form["new_password"]
                confirm = request.form["confirm_password"]
                if not verify_password(admin["password_hash"], current):
                    flash("Current password is incorrect.", "error")
                elif new_pw != confirm:
                    flash("New passwords do not match.", "error")
                elif len(new_pw) < 8:
                    flash("Password must be at least 8 characters.", "error")
                else:
                    with get_db() as conn, conn.cursor() as cur:
                        cur.execute("UPDATE admins SET password_hash=%s WHERE id=%s",
                                    (hash_password(new_pw), session["admin_id"]))
                        conn.commit()
                    log_activity("CHANGE_PASSWORD", "admins", session["admin_id"], "Password changed")
                    flash("Password changed successfully.", "success")
            return redirect(url_for("profile"))
        return render_template("profile.html", admin=admin)
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return redirect(url_for("dashboard"))


# ── Settings ───────────────────────────────────────────────────────────────────
@app.route("/settings", methods=["GET", "POST"])
@superadmin_required
def settings():
    if request.method == "POST":
        fields = ["app_name", "app_tagline", "accent_color", "primary_color",
                  "logo_icon", "date_format", "company_name", "items_per_page", "theme_mode"]
        try:
            with get_db() as conn, conn.cursor() as cur:
                for field in fields:
                    value = request.form.get(field, "").strip()
                    if value:
                        cur.execute("""
                            INSERT INTO app_settings (key, value) VALUES (%s,%s)
                            ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value
                        """, (field, value))
                conn.commit()
            log_activity("UPDATE_SETTINGS", "app_settings", None, "App settings updated")
            flash("Settings saved successfully!", "success")
        except Exception as exc:
            flash(f"Error saving settings: {exc}", "error")
        return redirect(url_for("settings"))
    return render_template("settings.html")


# ── Activity Log ───────────────────────────────────────────────────────────────
@app.route("/activity")
@login_required
def activity_log():
    page     = int(request.args.get("page", 1))
    per_page = 20
    offset   = (page - 1) * per_page
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT al.*, a.full_name AS admin_name, a.username
                FROM audit_log al LEFT JOIN admins a ON al.admin_id=a.id
                ORDER BY al.created_at DESC LIMIT %s OFFSET %s
            """, (per_page, offset))
            logs = cur.fetchall()
            cur.execute("SELECT COUNT(*) AS cnt FROM audit_log")
            total = (cur.fetchone() or {}).get("cnt", 0)
        total_pages = max(1, (total + per_page - 1) // per_page)
        return render_template("activity_log.html", logs=logs, page=page, total_pages=total_pages)
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return render_template("activity_log.html", logs=[], page=1, total_pages=1)


# ── Users ──────────────────────────────────────────────────────────────────────
@app.route("/users")
@login_required
def users():
    search = request.args.get("search", "")
    try:
        with get_db() as conn, conn.cursor() as cur:
            if search:
                cur.execute("""
                    SELECT u.*,
                           array_agg(ui.system ORDER BY ui.system)
                               FILTER (WHERE ui.system IS NOT NULL) AS systems
                    FROM users u
                    LEFT JOIN user_ids ui ON u.id=ui.user_id AND ui.is_active=TRUE
                    WHERE u.is_active=TRUE
                      AND (u.full_name ILIKE %s OR u.global_id ILIKE %s
                           OR u.email ILIKE %s OR u.adid ILIKE %s)
                    GROUP BY u.id ORDER BY u.full_name
                """, (f"%{search}%",)*4)
            else:
                cur.execute("""
                    SELECT u.*,
                           array_agg(ui.system ORDER BY ui.system)
                               FILTER (WHERE ui.system IS NOT NULL) AS systems
                    FROM users u
                    LEFT JOIN user_ids ui ON u.id=ui.user_id AND ui.is_active=TRUE
                    WHERE u.is_active=TRUE
                    GROUP BY u.id ORDER BY u.full_name
                """)
            users_list = cur.fetchall()
        return render_template("users.html", users=users_list, search=search)
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return render_template("users.html", users=[], search=search)


@app.route("/users/add", methods=["GET", "POST"])
@login_required
def add_user():
    if request.method == "POST":
        fn        = request.form["full_name"].strip()
        eid       = request.form["global_id"].strip()
        em        = request.form.get("email","").strip()
        dep       = request.form.get("section","").strip()
        adid      = request.form.get("adid","").strip()
        user_type = request.form.get("user_type","Normal User").strip()
        try:
            with get_db() as conn, conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO users (full_name, global_id, email, section, adid, user_type)
                    VALUES (%s,%s,%s,%s,%s,%s) RETURNING id
                """, (fn, eid, em, dep, adid, user_type))
                uid = cur.fetchone()["id"]
                for system in SYSTEMS:
                    slug = SYSTEM_SLUGS[system]
                    sid  = request.form.get(f"system_{slug}", "").strip()
                    if sid:
                        cur.execute(
                            "INSERT INTO user_ids (user_id, system, system_id, created_by)"
                            " VALUES (%s,%s,%s,%s)",
                            (uid, system, sid, session["admin_id"]))
                conn.commit()
            log_activity("ADD_USER", "users", uid, f"Added user '{fn}' ({eid})")
            flash(f"User '{fn}' added successfully!", "success")
            return redirect(url_for("users"))
        except Exception as exc:
            flash(f"Error: {exc}", "error")
    return render_template("add_user.html")


@app.route("/users/<int:user_id>")
@login_required
def user_detail(user_id: int):
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM users WHERE id=%s", (user_id,))
            user = cur.fetchone()
            if not user:
                flash("User not found.", "error")
                return redirect(url_for("users"))
            cur.execute("""
                SELECT ui.*, a.username AS created_by_name
                FROM user_ids ui LEFT JOIN admins a ON ui.created_by=a.id
                WHERE ui.user_id=%s ORDER BY ui.system
            """, (user_id,))
            ids = cur.fetchall()
        return render_template("user_detail.html", user=user, ids=ids)
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return redirect(url_for("users"))


@app.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
def edit_user(user_id: int):
    try:
        with get_db() as conn, conn.cursor() as cur:
            if request.method == "POST":
                cur.execute("""
                    UPDATE users SET full_name=%s, global_id=%s, email=%s,
                                     section=%s, adid=%s, user_type=%s WHERE id=%s
                """, (request.form["full_name"], request.form["global_id"],
                      request.form.get("email",""), request.form.get("section",""),
                      request.form.get("adid","").strip(),
                      request.form.get("user_type","Normal User").strip(),
                      user_id))
                for system in SYSTEMS:
                    slug = SYSTEM_SLUGS[system]
                    sid  = request.form.get(f"system_{slug}", "").strip()
                    cur.execute("SELECT id FROM user_ids WHERE user_id=%s AND system=%s",
                                (user_id, system))
                    existing = cur.fetchone()
                    if sid:
                        if existing:
                            cur.execute("UPDATE user_ids SET system_id=%s, is_active=TRUE WHERE user_id=%s AND system=%s",
                                        (sid, user_id, system))
                        else:
                            cur.execute("INSERT INTO user_ids (user_id, system, system_id, created_by) VALUES (%s,%s,%s,%s)",
                                        (user_id, system, sid, session["admin_id"]))
                    elif existing:
                        cur.execute("UPDATE user_ids SET is_active=FALSE WHERE user_id=%s AND system=%s",
                                    (user_id, system))
                conn.commit()
                log_activity("EDIT_USER", "users", user_id, f"Updated user ID {user_id}")
                flash("User updated successfully!", "success")
                return redirect(url_for("user_detail", user_id=user_id))

            cur.execute("SELECT * FROM users WHERE id=%s", (user_id,))
            user = cur.fetchone()
            cur.execute("SELECT system, system_id FROM user_ids WHERE user_id=%s AND is_active=TRUE",
                        (user_id,))
            ids: dict[str, str] = {r["system"]: r["system_id"] for r in cur.fetchall()}
        return render_template("edit_user.html", user=user, ids=ids)
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return redirect(url_for("users"))


@app.route("/users/<int:user_id>/delete", methods=["POST"])
@login_required
def delete_user(user_id: int):
    """Permanently delete a user and all their system ID records."""
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT full_name, global_id FROM users WHERE id=%s", (user_id,))
            u = cur.fetchone()
            if not u:
                flash("User not found.", "error")
                return redirect(url_for("users"))
            # Hard delete: remove all system IDs then the user record
            cur.execute("DELETE FROM user_ids WHERE user_id=%s", (user_id,))
            cur.execute("DELETE FROM users WHERE id=%s", (user_id,))
            conn.commit()
        log_activity("DELETE_USER", "users", user_id,
                     f"Permanently deleted '{u['full_name']}' ({u['global_id']})")
        flash(f"User '{u['full_name']}' permanently deleted.", "success")
    except Exception as exc:
        flash(f"Error: {exc}", "error")
    return redirect(url_for("users"))


@app.route("/users/<int:user_id>/delete-system-id", methods=["POST"])
@login_required
def delete_system_id(user_id: int):
    """Remove (hard delete) a specific system ID record from a user."""
    system = request.form.get("system", "").strip()
    if system not in SYSTEMS:
        flash("Invalid system.", "error")
        return redirect(url_for("user_detail", user_id=user_id))
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT full_name FROM users WHERE id=%s", (user_id,))
            u = cur.fetchone()
            cur.execute("SELECT system_id FROM user_ids WHERE user_id=%s AND system=%s",
                        (user_id, system))
            existing = cur.fetchone()
            if not existing:
                flash(f"No {system} ID found for this user.", "warning")
                return redirect(url_for("user_detail", user_id=user_id))
            # Hard delete the system ID row
            cur.execute("DELETE FROM user_ids WHERE user_id=%s AND system=%s", (user_id, system))
            conn.commit()
        log_activity("DELETE_SYSTEM_ID", "user_ids", user_id,
                     f"Deleted {system} ID '{existing['system_id']}' from '{u['full_name']}'")
        flash(f"{system} ID deleted from {u['full_name']}.", "success")
    except Exception as exc:
        flash(f"Error: {exc}", "error")
    return redirect(url_for("user_detail", user_id=user_id))


# ── System View ────────────────────────────────────────────────────────────────
@app.route("/system/<path:system_name>")
@login_required
def system_view(system_name: str):
    if system_name not in SYSTEMS:
        flash(f"Unknown system: {system_name}", "error")
        return redirect(url_for("dashboard"))
    search   = request.args.get("search", "")
    sort_by  = request.args.get("sort", "full_name")
    sort_dir = request.args.get("dir",  "asc")
    valid_sorts = {"full_name", "global_id", "system_id", "created_at"}
    if sort_by not in valid_sorts: sort_by = "full_name"
    order     = f"u.{sort_by}" if sort_by in {"full_name","global_id"} else f"ui.{sort_by}"
    direction = "DESC" if sort_dir == "desc" else "ASC"
    try:
        with get_db() as conn, conn.cursor() as cur:
            base_q = """
                SELECT u.id AS user_id, u.full_name, u.global_id, u.email,
                       u.section, u.user_type, u.adid, ui.system_id, ui.created_at
                FROM user_ids ui JOIN users u ON ui.user_id=u.id
                WHERE ui.system=%s AND ui.is_active=TRUE
            """
            if search:
                cur.execute(
                    base_q + f" AND (u.full_name ILIKE %s OR u.global_id ILIKE %s"
                             f" OR ui.system_id ILIKE %s OR u.section ILIKE %s)"
                             f" ORDER BY {order} {direction}",
                    (system_name, f"%{search}%", f"%{search}%", f"%{search}%", f"%{search}%"))
            else:
                cur.execute(base_q + f" ORDER BY {order} {direction}", (system_name,))
            records = cur.fetchall()
            cur.execute("SELECT COUNT(*) AS cnt FROM user_ids WHERE system=%s AND is_active=TRUE",
                        (system_name,))
            total_count = (cur.fetchone() or {}).get("cnt", 0)
        return render_template("system_view.html", records=records, system=system_name,
                               search=search, total_count=total_count,
                               sort_by=sort_by, sort_dir=sort_dir,
                               color=system_color(system_name),
                               icon=system_icon(system_name))
    except Exception as exc:
        flash(f"Error: {exc}", "error")
        return render_template("system_view.html", records=[], system=system_name,
                               search=search, total_count=0, sort_by="full_name",
                               sort_dir="asc", color=system_color(system_name),
                               icon=system_icon(system_name))


@app.route("/system/<path:system_name>/export")
@login_required
def export_system(system_name: str):
    if system_name not in SYSTEMS:
        return redirect(url_for("dashboard"))
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT u.full_name, u.global_id, u.email, u.section, u.user_type,
                       ui.system_id, ui.created_at
                FROM user_ids ui JOIN users u ON ui.user_id=u.id
                WHERE ui.system=%s AND ui.is_active=TRUE ORDER BY u.full_name
            """, (system_name,))
            records = cur.fetchall()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["No.", "Global ID", "Name", "Email", "Section",
                         "User Type", f"{system_name} ID", "Assigned Date"])
        for idx, r in enumerate(records, 1):
            writer.writerow([idx, r["global_id"], r["full_name"],
                             r["email"] or "", r["section"] or "",
                             r["user_type"] or "", r["system_id"],
                             r["created_at"].strftime("%Y-%m-%d") if r["created_at"] else ""])
        output.seek(0)
        safe_name = re.sub(r'[^\w]', '_', system_name)
        return Response(output.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment;filename={safe_name}_ids.csv"})
    except Exception as exc:
        flash(f"Export error: {exc}", "error")
        return redirect(url_for("system_view", system_name=system_name))


# ── Delete system ID directly from system view ─────────────────────────────────
@app.route("/system/<path:system_name>/delete-id", methods=["POST"])
@login_required
def delete_system_id_from_view(system_name: str):
    """Delete a user's system ID directly from the system view page."""
    if system_name not in SYSTEMS:
        flash("Invalid system.", "error")
        return redirect(url_for("dashboard"))
    user_id = request.form.get("user_id", type=int)
    if not user_id:
        flash("Invalid user.", "error")
        return redirect(url_for("system_view", system_name=system_name))
    try:
        with get_db() as conn, conn.cursor() as cur:
            cur.execute("SELECT full_name FROM users WHERE id=%s", (user_id,))
            u = cur.fetchone()
            cur.execute("SELECT system_id FROM user_ids WHERE user_id=%s AND system=%s",
                        (user_id, system_name))
            existing = cur.fetchone()
            if not existing:
                flash(f"No {system_name} ID found for this user.", "warning")
                return redirect(url_for("system_view", system_name=system_name))
            cur.execute("DELETE FROM user_ids WHERE user_id=%s AND system=%s",
                        (user_id, system_name))
            conn.commit()
        log_activity("DELETE_SYSTEM_ID", "user_ids", user_id,
                     f"Deleted {system_name} ID '{existing['system_id']}' from '{u['full_name']}'")
        flash(f"{system_name} ID deleted from {u['full_name']}.", "success")
    except Exception as exc:
        flash(f"Error: {exc}", "error")
    return redirect(url_for("system_view", system_name=system_name))


# ── Upload ─────────────────────────────────────────────────────────────────────
@app.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST" and "file" in request.files:
        file = request.files["file"]
        if not file.filename or not allowed_file(file.filename):
            flash("Invalid file type. Use .xlsx, .xls, or .csv", "error")
            return redirect(request.url)
        target_systems = request.form.getlist("target_systems")
        if not target_systems:
            flash("Please select at least one system to import for.", "error")
            return redirect(request.url)
        filename = secure_filename(file.filename)
        filepath = os.path.join(UPLOAD_DIR, filename)
        file.save(filepath)
        try:
            df = pd.read_csv(filepath) if filename.endswith(".csv") else pd.read_excel(filepath)
            # Normalize column names: strip, lowercase, spaces→underscores
            df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
            # Accept 'name' as alias for 'full_name'
            if "name" in df.columns and "full_name" not in df.columns:
                df = df.rename(columns={"name": "full_name"})
            if not {"full_name", "global_id"}.issubset(set(df.columns)):
                flash("File must have columns: name (or full_name), global_id", "error")
                os.remove(filepath)
                return redirect(request.url)
            success, skipped, errors = 0, 0, []
            with get_db() as conn, conn.cursor() as cur:
                for _, row in df.iterrows():
                    try:
                        fn    = str(row.get("full_name", "")).strip()
                        gid   = str(row.get("global_id", "")).strip()
                        email = str(row.get("email", "") or "").strip()
                        adid  = str(row.get("adid", "") or "").strip()
                        sect  = str(row.get("section", "") or "").strip()
                        utype = str(row.get("user_type", "") or "Normal User").strip()
                        if not fn or not gid:
                            skipped += 1; continue
                        cur.execute("SELECT id FROM users WHERE global_id=%s", (gid,))
                        eu = cur.fetchone()
                        if eu:
                            uid: int = eu["id"]
                            # Update email/section/user_type if provided
                            cur.execute("""
                                UPDATE users SET
                                    email     = COALESCE(NULLIF(%s,''), email),
                                    section   = COALESCE(NULLIF(%s,''), section),
                                    user_type = COALESCE(NULLIF(%s,''), user_type)
                                WHERE id=%s
                            """, (email, sect, utype, uid))
                        else:
                            cur.execute("""
                                INSERT INTO users
                                    (full_name, global_id, email, section, adid, user_type)
                                VALUES (%s,%s,%s,%s,%s,%s) RETURNING id
                            """, (fn, gid, email, sect, adid, utype or "Normal User"))
                            uid = cur.fetchone()["id"]
                        # Import system IDs using slugs
                        for system in target_systems:
                            if system not in SYSTEMS: continue
                            slug = SYSTEM_SLUGS[system]
                            val  = row.get(slug)
                            if pd.notna(val) and str(val).strip():
                                sid = str(val).strip()
                                cur.execute("SELECT id FROM user_ids WHERE user_id=%s AND system=%s",
                                            (uid, system))
                                if cur.fetchone():
                                    cur.execute("UPDATE user_ids SET system_id=%s WHERE user_id=%s AND system=%s",
                                                (sid, uid, system))
                                else:
                                    cur.execute("INSERT INTO user_ids (user_id,system,system_id,created_by) VALUES (%s,%s,%s,%s)",
                                                (uid, system, sid, session["admin_id"]))
                        success += 1
                    except Exception as re:
                        errors.append(f"Row '{row.get('global_id','?')}': {re}")
                conn.commit()
            os.remove(filepath)
            log_activity("BATCH_UPLOAD", "users", None,
                         f"'{filename}' → {','.join(target_systems)}: {success} ok, {len(errors)} err")
            flash(f"Import complete! {success} users processed, {skipped} skipped.", "success")
            for e in errors[:5]: flash(e, "error")
        except Exception as exc:
            flash(f"File processing error: {exc}", "error")
            if os.path.exists(filepath): os.remove(filepath)
        return redirect(url_for("users"))
    return render_template("upload.html")


@app.route("/upload/template")
@login_required
def download_template():
    systems = request.args.getlist("systems")
    # Validate
    systems = [s for s in systems if s in SYSTEMS]
    if not systems:
        systems = SYSTEMS
    # Build columns: fixed user columns + one column per system using its slug
    cols = ["name", "global_id", "email", "section", "user_type"]
    for s in systems:
        cols.append(SYSTEM_SLUGS[s])
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(cols)
    samples = [
        ["Daisuke Nakayama", "nakayada", "daisuke.nakayama@example.com", "Engineering",   "Normal User"],
        ["Yutaka Nishida",   "nishidyt", "yutaka.nishida@example.com",   "",              "Normal User"],
        ["Alpie Hatulan",    "hatulaal", "alpie.hatulan@example.com",    "IQC/SQC",       "Normal User"],
    ]
    for i, s in enumerate(samples):
        row = s[:]
        for sys in systems:
            row.append(f"{SYSTEM_SLUGS[sys].upper()}-ID-00{i+1}")
        writer.writerow(row)
    output.seek(0)
    safe_label = "_".join(re.sub(r'[^\w]', '', SYSTEM_SLUGS[s]) for s in systems[:3])
    if len(systems) > 3: safe_label += "_etc"
    return Response(output.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment;filename=template_{safe_label}.csv"})


# ── API ────────────────────────────────────────────────────────────────────────
@app.route("/api/stats")
@login_required
def api_stats():
    try:
        with get_db() as conn, conn.cursor() as cur:
            data: dict[str, int] = {}
            for s in SYSTEMS:
                cur.execute("SELECT COUNT(*) AS cnt FROM user_ids WHERE system=%s AND is_active=TRUE", (s,))
                data[s] = (cur.fetchone() or {}).get("cnt", 0)
        return jsonify(data)
    except Exception:
        return jsonify({})


# ── Main ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
