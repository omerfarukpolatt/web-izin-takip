from functools import wraps
from flask import Blueprint, current_app, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash
from extensions import init_db
from services.leave_service import authenticate_employee

auth_bp = Blueprint("auth", __name__)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)

    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("auth.login"))
        if session.get("role") != "admin":
            return redirect(url_for("employee.dashboard"))
        return f(*args, **kwargs)

    return decorated


def employee_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("auth.login"))
        if session.get("role") != "employee" or not session.get("employee_id"):
            return redirect(url_for("admin.dashboard"))
        return f(*args, **kwargs)

    return decorated


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    init_db()
    if session.get("logged_in"):
        if session.get("role") == "admin":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("employee.dashboard"))

    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        admin_username = current_app.config["ADMIN_USERNAME"]
        admin_pw_hash = current_app.config["ADMIN_PASSWORD_HASH"]

        if username == admin_username and check_password_hash(admin_pw_hash, password):
            session.clear()
            session["logged_in"] = True
            session["role"] = "admin"
            session["display_name"] = "Admin"
            return redirect(url_for("admin.dashboard"))

        emp = authenticate_employee(username, password)
        if emp and emp.get("password_hash") and check_password_hash(emp["password_hash"], password):
            session.clear()
            session["logged_in"] = True
            session["role"] = "employee"
            session["employee_id"] = emp["id"]
            session["display_name"] = emp["full_name"]
            return redirect(url_for("employee.dashboard"))

        error = "Kullanıcı adı veya şifre hatalı."

    return render_template("login.html", error=error)


@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
