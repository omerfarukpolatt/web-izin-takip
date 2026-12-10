from datetime import date, datetime
from flask import Blueprint, redirect, render_template, request, url_for
from psycopg2 import IntegrityError
from routes.auth import admin_required
from services.mail_service import notify_employee_request_decision
from services.leave_calculator import (
    get_daily_ledger,
    get_employee_summary,
    get_used_leaves_list,
    tr_sort_key,
)
from services.leave_service import (
    add_leave_range,
    approve_leave_request,
    create_employee,
    delete_employee,
    delete_leave_range,
    delete_single_leave,
    fetch_active_employees_and_usages,
    fetch_leave_requests,
    reject_leave_request,
    update_employee,
    update_leave_note,
)

admin_bp = Blueprint("admin", __name__)


def _parse_date_safe(val: str | None, fallback: date) -> date:
    if not val:
        return fallback
    try:
        return datetime.strptime(val, "%Y-%m-%d").date()
    except ValueError:
        return fallback


@admin_bp.route("/")
@admin_required
def dashboard():
    today = date.today()
    as_of = _parse_date_safe(request.args.get("as_of"), today)
    as_of_str = as_of.isoformat()

    employees_raw, usage_map = fetch_active_employees_and_usages()
    employees = sorted(employees_raw, key=lambda e: tr_sort_key(e["full_name"]))

    summaries = []
    summary_by_id = {}
    for emp in employees:
        s = get_employee_summary(emp, usage_map.get(emp["id"], {}), as_of)
        summaries.append({"emp": emp, **s})
        summary_by_id[emp["id"]] = s

    emp_id_arg = request.args.get("emp_id")
    edit_emp = request.args.get("edit_emp") == "1"
    selected_emp = None
    selected_summary = None
    used_leaves = []
    ledger = []

    v_start = _parse_date_safe(request.args.get("view_start"), date(as_of.year, 1, 1))
    v_end = _parse_date_safe(request.args.get("view_end"), date(as_of.year, 12, 31))
    view_start_str = v_start.isoformat()
    view_end_str = v_end.isoformat()

    if emp_id_arg:
        for emp in employees:
            if str(emp["id"]) == str(emp_id_arg):
                selected_emp = emp
                selected_summary = summary_by_id[emp["id"]]
                emp_usages = usage_map.get(emp["id"], {})
                used_leaves = get_used_leaves_list(emp_usages)
                ledger = get_daily_ledger(selected_emp, emp_usages, v_start, v_end)
                break

    pending_requests = fetch_leave_requests(status="pending")
    recent_requests = fetch_leave_requests()[:20]
    message = request.args.get("msg")

    return render_template(
        "admin_dashboard.html",
        employees=employees,
        summaries=summaries,
        as_of=as_of,
        as_of_str=as_of_str,
        selected_emp=selected_emp,
        selected_summary=selected_summary,
        edit_emp=edit_emp,
        used_leaves=used_leaves,
        ledger=ledger,
        view_start_str=view_start_str,
        view_end_str=view_end_str,
        pending_requests=pending_requests,
        recent_requests=recent_requests,
        message=message,
    )


@admin_bp.route("/add-employee", methods=["POST"])
@admin_required
def add_employee():
    full_name = request.form["full_name"]
    hire_date = request.form["hire_date"]
    carried_over_days = int(request.form.get("carried_over_days") or 0)
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    email = request.form.get("email", "")

    if username.strip() and not password.strip():
        return redirect(url_for("admin.dashboard", msg="Kullanıcı adı girildiğinde şifre de belirlemelisin."))

    try:
        new_id = create_employee(
            full_name=full_name,
            hire_date=hire_date,
            carried_over_days=carried_over_days,
            username=username,
            password=password,
            email=email,
        )
    except IntegrityError:
        return redirect(url_for("admin.dashboard", msg="Bu kullanıcı adı zaten kullanımda."))

    return redirect(url_for("admin.dashboard", emp_id=new_id, msg="Personel eklendi."))


@admin_bp.route("/edit-employee/<int:employee_id>", methods=["POST"])
@admin_required
def edit_employee(employee_id: int):
    full_name = request.form["full_name"]
    hire_date = request.form["hire_date"]
    carried_over_days = int(request.form.get("carried_over_days") or 0)
    username = request.form.get("username", "")
    new_password = request.form.get("new_password", "")
    email = request.form.get("email", "")
    as_of_str = request.form.get("as_of") or date.today().isoformat()

    try:
        update_employee(
            employee_id=employee_id,
            full_name=full_name,
            hire_date=hire_date,
            carried_over_days=carried_over_days,
            username=username,
            new_password=new_password,
            email=email,
        )
    except IntegrityError:
        return redirect(
            url_for("admin.dashboard", emp_id=employee_id, edit_emp=1, as_of=as_of_str, msg="Bu kullanıcı adı başka bir personele ait.")
        )

    return redirect(url_for("admin.dashboard", emp_id=employee_id, as_of=as_of_str, msg="Personel bilgileri güncellendi."))


@admin_bp.route("/delete-employee/<int:employee_id>", methods=["POST"])
@admin_required
def delete_employee_route(employee_id: int):
    as_of_str = request.form.get("as_of") or date.today().isoformat()
    delete_employee(employee_id)
    return redirect(url_for("admin.dashboard", as_of=as_of_str, msg="Personel ve ilgili izin kayıtları silindi."))


@admin_bp.route("/add-leave", methods=["POST"])
@admin_required
def add_leave():
    employee_id = int(request.form["employee_id"])
    start_date = datetime.strptime(request.form["start_date"], "%Y-%m-%d").date()
    end_date = datetime.strptime(request.form["end_date"], "%Y-%m-%d").date()
    skip_sunday = request.form.get("skip_sunday") == "1"
    note = request.form.get("note", "")

    if end_date < start_date:
        return redirect(url_for("admin.dashboard", emp_id=employee_id, msg="Bitiş tarihi başlangıçtan küçük olamaz."))

    added_count, skipped_holidays = add_leave_range(employee_id, start_date, end_date, skip_sunday=skip_sunday, note=note)
    msg = f"{added_count} gün izin işlendi."
    if skipped_holidays > 0:
        msg += f" ({skipped_holidays} gün resmi tatil olduğu için düşülmedi.)"
    return redirect(url_for("admin.dashboard", emp_id=employee_id, msg=msg))


@admin_bp.route("/delete-leave", methods=["POST"])
@admin_required
def delete_leave():
    employee_id = int(request.form["employee_id"])
    leave_date = request.form["leave_date"]
    as_of_str = request.form.get("as_of") or date.today().isoformat()

    delete_single_leave(employee_id, leave_date)
    formatted_d = datetime.strptime(leave_date, "%Y-%m-%d").strftime("%d/%m/%Y")
    return redirect(url_for("admin.dashboard", emp_id=employee_id, as_of=as_of_str, msg=f"{formatted_d} tarihli izin kaydı silindi."))


@admin_bp.route("/delete-leave-range", methods=["POST"])
@admin_required
def delete_leave_range_route():
    employee_id = int(request.form["employee_id"])
    del_start = request.form["del_start"]
    del_end = request.form["del_end"]
    as_of_str = request.form.get("as_of") or date.today().isoformat()

    if del_end < del_start:
        return redirect(url_for("admin.dashboard", emp_id=employee_id, as_of=as_of_str, msg="Silme bitiş tarihi başlangıçtan küçük olamaz."))

    deleted_count = delete_leave_range(employee_id, del_start, del_end)
    return redirect(url_for("admin.dashboard", emp_id=employee_id, as_of=as_of_str, msg=f"{deleted_count} adet izin kaydı silindi."))


@admin_bp.route("/update-leave-note", methods=["POST"])
@admin_required
def update_leave_note_route():
    employee_id = int(request.form["employee_id"])
    leave_date = request.form["leave_date"]
    note = request.form.get("note", "")
    as_of_str = request.form.get("as_of") or date.today().isoformat()

    update_leave_note(employee_id, leave_date, note)
    return redirect(url_for("admin.dashboard", emp_id=employee_id, as_of=as_of_str, msg="İzin notu güncellendi."))


@admin_bp.route("/requests/<int:request_id>/approve", methods=["POST"])
@admin_required
def approve_request(request_id: int):
    as_of_str = request.form.get("as_of") or date.today().isoformat()
    admin_note = request.form.get("admin_note", "")

    result = approve_leave_request(request_id, admin_note=admin_note)
    if not result:
        return redirect(url_for("admin.dashboard", as_of=as_of_str, msg="Talep bulunamadı veya zaten sonuçlandırılmış."))

    notify_employee_request_decision(
        employee_email=result["request"].get("employee_email"),
        employee_name=result["request"]["full_name"],
        start_date_str=result["request"]["start_date"].strftime("%d/%m/%Y"),
        end_date_str=result["request"]["end_date"].strftime("%d/%m/%Y"),
        approved=True,
        added_days=result["added"],
        admin_note=admin_note,
    )

    msg = f"{result['request']['full_name']} için talep onaylandı ({result['added']} gün işlendi)."
    return redirect(url_for("admin.dashboard", emp_id=result["request"]["employee_id"], as_of=as_of_str, msg=msg))


@admin_bp.route("/requests/<int:request_id>/reject", methods=["POST"])
@admin_required
def reject_request(request_id: int):
    as_of_str = request.form.get("as_of") or date.today().isoformat()
    admin_note = request.form.get("admin_note", "")

    req = reject_leave_request(request_id, admin_note=admin_note)
    if not req:
        return redirect(url_for("admin.dashboard", as_of=as_of_str, msg="Talep bulunamadı veya zaten sonuçlandırılmış."))

    notify_employee_request_decision(
        employee_email=req.get("employee_email"),
        employee_name=req["full_name"],
        start_date_str=req["start_date"].strftime("%d/%m/%Y"),
        end_date_str=req["end_date"].strftime("%d/%m/%Y"),
        approved=False,
        added_days=0,
        admin_note=admin_note,
    )

    return redirect(url_for("admin.dashboard", as_of=as_of_str, msg=f"{req['full_name']} için izin talebi reddedildi."))

