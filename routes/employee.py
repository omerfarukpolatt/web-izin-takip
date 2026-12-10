from datetime import date, datetime
from flask import Blueprint, redirect, render_template, request, session, url_for
from routes.auth import employee_required
from services.leave_calculator import (
    count_applicable_leave_days,
    get_employee_summary,
    get_used_leaves_list,
)
from services.leave_service import (
    cancel_own_leave_request,
    create_leave_request,
    fetch_active_employees_and_usages,
    fetch_leave_requests,
)
from services.mail_service import notify_admin_new_leave_request

employee_bp = Blueprint("employee", __name__)


@employee_bp.route("/panel")
@employee_required
def dashboard():
    emp_id = session["employee_id"]
    as_of_str = request.args.get("as_of") or date.today().isoformat()
    as_of = datetime.strptime(as_of_str, "%Y-%m-%d").date()

    employees, usage_map = fetch_active_employees_and_usages()
    emp = next((e for e in employees if e["id"] == emp_id), None)
    if not emp:
        session.clear()
        return redirect(url_for("auth.login"))

    emp_usages = usage_map.get(emp_id, {})
    summary = get_employee_summary(emp, emp_usages, as_of)
    used_leaves = get_used_leaves_list(emp_usages)
    requests_list = fetch_leave_requests(employee_id=emp_id)

    message = request.args.get("msg")
    return render_template(
        "employee_dashboard.html",
        employee=emp,
        summary=summary,
        used_leaves=used_leaves,
        requests_list=requests_list,
        as_of=as_of,
        as_of_str=as_of_str,
        message=message,
    )


@employee_bp.route("/panel/request-leave", methods=["POST"])
@employee_required
def request_leave():
    init_db()
    emp_id = session["employee_id"]
    as_of_str = request.form.get("as_of") or date.today().isoformat()
    start_str = request.form.get("start_date", "")
    end_str = request.form.get("end_date", "")
    skip_sunday = request.form.get("skip_sunday", "1") == "1"
    note = request.form.get("note", "")

    if not start_str or not end_str:
        return redirect(url_for("employee.dashboard", as_of=as_of_str, msg="Başlangıç ve bitiş tarihi seçmelisin."))

    start_date = datetime.strptime(start_str, "%Y-%m-%d").date()
    end_date = datetime.strptime(end_str, "%Y-%m-%d").date()
    if end_date < start_date:
        return redirect(url_for("employee.dashboard", as_of=as_of_str, msg="Bitiş tarihi başlangıçtan küçük olamaz."))

    _, usage_map = fetch_active_employees_and_usages()
    existing_dates = set(usage_map.get(emp_id, {}).keys())
    preview = count_applicable_leave_days(start_date, end_date, skip_sunday=skip_sunday, existing_dates=existing_dates)

    if preview["applicable_days"] <= 0:
        return redirect(
            url_for(
                "employee.dashboard",
                as_of=as_of_str,
                msg="Seçilen aralıkta düşülecek yeni iş günü bulunamadı (tatil veya zaten işlenmiş gün olabilir).",
            )
        )

      create_leave_request(
        employee_id=emp_id,
        start_date=start_date,
        end_date=end_date,
        skip_sunday=skip_sunday,
        note=note,
    )

    employees, _ = fetch_active_employees_and_usages()
    emp = next((e for e in employees if e["id"] == emp_id), None)
    notify_admin_new_leave_request(
        employee_name=emp["full_name"] if emp else "Personel",
        start_date_str=start_date.strftime("%d/%m/%Y"),
        end_date_str=end_date.strftime("%d/%m/%Y"),
        applicable_days=preview["applicable_days"],
        note=note,
    )

    return redirect(
        url_for(
            "employee.dashboard",
            as_of=as_of_str,
            msg=f"İzin talebin oluşturuldu ({preview['applicable_days']} iş günü, admin onayına gönderildi).",
        )
    )


@employee_bp.route("/panel/cancel-request/<int:request_id>", methods=["POST"])
@employee_required
def cancel_request(request_id: int):
    init_db()
    emp_id = session["employee_id"]
    as_of_str = request.form.get("as_of") or date.today().isoformat()
    ok = cancel_own_leave_request(request_id=request_id, employee_id=emp_id)
    msg = "Bekleyen izin talebin iptal edildi." if ok else "Talep bulunamadı veya zaten işleme alınmış."
    return redirect(url_for("employee.dashboard", as_of=as_of_str, msg=msg))
