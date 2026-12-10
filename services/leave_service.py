from datetime import date, datetime, timedelta
from werkzeug.security import generate_password_hash
from extensions import get_db, get_dict_cursor
from services.leave_calculator import get_tr_holidays


def fetch_active_employees_and_usages():
    with get_db() as conn:
        with get_dict_cursor(conn) as cur:
            cur.execute("""
                SELECT id, full_name, email, hire_date, carried_over_days, is_active, username, role
                FROM employees
                WHERE is_active = TRUE;
            """)
            employees = cur.fetchall()

            cur.execute("SELECT employee_id, leave_date, note FROM leave_usages;")
            usages = cur.fetchall()

    usage_map: dict[int, dict[date, str]] = {e["id"]: {} for e in employees}
    for u in usages:
        if u["employee_id"] in usage_map:
            usage_map[u["employee_id"]][u["leave_date"]] = u["note"] or ""
    return employees, usage_map


def fetch_employee_by_id(employee_id: int):
    with get_db() as conn:
        with get_dict_cursor(conn) as cur:
            cur.execute("""
                SELECT id, full_name, email, hire_date, carried_over_days, is_active, username, role
                FROM employees
                WHERE id = %s AND is_active = TRUE;
            """, (employee_id,))
            return cur.fetchone()


def authenticate_employee(username: str, password: str):
    with get_db() as conn:
        with get_dict_cursor(conn) as cur:
            cur.execute("""
                SELECT id, full_name, hire_date, carried_over_days, is_active, username, password_hash, role
                FROM employees
                WHERE LOWER(username) = LOWER(%s) AND is_active = TRUE;
            """, (username.strip(),))
            emp = cur.fetchone()
    return emp


def create_employee(
    full_name: str,
    hire_date: str,
    carried_over_days: int = 0,
    username: str | None = None,
    password: str | None = None,
    email: str | None = None,
):
    clean_username = (username or "").strip() or None
    clean_email = (email or "").strip() or None
    password_hash = generate_password_hash(password) if (clean_username and password) else None

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO employees (full_name, hire_date, carried_over_days, username, password_hash, role, email)
                VALUES (%s, %s, %s, %s, %s, 'employee', %s)
                RETURNING id;
                """,
                (full_name.strip(), hire_date, carried_over_days, clean_username, password_hash, clean_email),
            )
            new_id = cur.fetchone()[0]
        conn.commit()
    return new_id


def update_employee(
    employee_id: int,
    full_name: str,
    hire_date: str,
    carried_over_days: int = 0,
    username: str | None = None,
    new_password: str | None = None,
    email: str | None = None,
):
    clean_username = (username or "").strip() or None
    clean_email = (email or "").strip() or None

    with get_db() as conn:
        with conn.cursor() as cur:
            if new_password and new_password.strip():
                pw_hash = generate_password_hash(new_password.strip())
                cur.execute(
                    """
                    UPDATE employees
                    SET full_name = %s, hire_date = %s, carried_over_days = %s, username = %s, password_hash = %s, email = %s
                    WHERE id = %s;
                    """,
                    (full_name.strip(), hire_date, carried_over_days, clean_username, pw_hash, clean_email, employee_id),
                )
            else:
                cur.execute(
                    """
                    UPDATE employees
                    SET full_name = %s, hire_date = %s, carried_over_days = %s, username = %s, email = %s
                    WHERE id = %s;
                    """,
                    (full_name.strip(), hire_date, carried_over_days, clean_username, clean_email, employee_id),
                )
        conn.commit()



def delete_employee(employee_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM employees WHERE id = %s;", (employee_id,))
        conn.commit()


def add_leave_range(
    employee_id: int,
    start_date: date,
    end_date: date,
    skip_sunday: bool = True,
    note: str = "",
) -> tuple[int, int]:
    years = list(range(start_date.year, end_date.year + 1))
    tr_holidays = get_tr_holidays(years)

    cur_date = start_date
    added_count = 0
    skipped_holidays = 0

    with get_db() as conn:
        with conn.cursor() as cur:
            while cur_date <= end_date:
                if cur_date in tr_holidays:
                    skipped_holidays += 1
                    cur_date += timedelta(days=1)
                    continue
                if skip_sunday and cur_date.weekday() == 6:
                    cur_date += timedelta(days=1)
                    continue

                cur.execute(
                    """
                    INSERT INTO leave_usages (employee_id, leave_date, note)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (employee_id, leave_date) DO NOTHING;
                    """,
                    (employee_id, cur_date, note.strip()),
                )
                added_count += 1
                cur_date += timedelta(days=1)
        conn.commit()

    return added_count, skipped_holidays


def delete_single_leave(employee_id: int, leave_date: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM leave_usages WHERE employee_id = %s AND leave_date = %s;",
                (employee_id, leave_date),
            )
        conn.commit()


def delete_leave_range(employee_id: int, del_start: str, del_end: str) -> int:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM leave_usages
                WHERE employee_id = %s AND leave_date >= %s AND leave_date <= %s;
                """,
                (employee_id, del_start, del_end),
            )
            deleted_count = cur.rowcount
        conn.commit()
    return deleted_count


def update_leave_note(employee_id: int, leave_date: str, note: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE leave_usages
                SET note = %s
                WHERE employee_id = %s AND leave_date = %s;
                """,
                (note.strip(), employee_id, leave_date),
            )
        conn.commit()


def create_leave_request(
    employee_id: int,
    start_date: date,
    end_date: date,
    skip_sunday: bool = True,
    note: str = "",
):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO leave_requests (employee_id, start_date, end_date, skip_sunday, note, status)
                VALUES (%s, %s, %s, %s, %s, 'pending')
                RETURNING id;
                """,
                (employee_id, start_date, end_date, skip_sunday, note.strip()),
            )
            req_id = cur.fetchone()[0]
        conn.commit()
    return req_id


def fetch_leave_requests(employee_id: int | None = None, status: str | None = None):
    query = """
        SELECT
            lr.id,
            lr.employee_id,
            e.full_name,
            e.hire_date,
            lr.start_date,
            lr.end_date,
            lr.skip_sunday,
            lr.note,
            lr.status,
            lr.admin_note,
            lr.created_at,
            lr.reviewed_at
        FROM leave_requests lr
        JOIN employees e ON e.id = lr.employee_id
        WHERE e.is_active = TRUE
    """
    params = []
    if employee_id is not None:
        query += " AND lr.employee_id = %s"
        params.append(employee_id)
    if status:
        query += " AND lr.status = %s"
        params.append(status)
    query += " ORDER BY lr.created_at DESC, lr.id DESC;"

    with get_db() as conn:
        with get_dict_cursor(conn) as cur:
            cur.execute(query, params)
            return cur.fetchall()


def cancel_own_leave_request(request_id: int, employee_id: int) -> bool:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM leave_requests
                WHERE id = %s AND employee_id = %s AND status = 'pending';
                """,
                (request_id, employee_id),
            )
            return cur.rowcount > 0


def approve_leave_request(request_id: int, admin_note: str = ""):
    with get_db() as conn:
        with get_dict_cursor(conn) as cur:
            cur.execute("SELECT * FROM leave_requests WHERE id = %s;", (request_id,))
            req = cur.fetchone()
            if not req or req["status"] != "pending":
                return None

        added, skipped_holidays = add_leave_range(
            employee_id=req["employee_id"],
            start_date=req["start_date"],
            end_date=req["end_date"],
            skip_sunday=bool(req["skip_sunday"]),
            note=req["note"] or "Onaylanan izin talebi",
        )

        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE leave_requests
                SET status = 'approved', admin_note = %s, reviewed_at = %s
                WHERE id = %s;
                """,
                (admin_note.strip(), datetime.now(), request_id),
            )
        conn.commit()
    return {"request": req, "added": added, "skipped_holidays": skipped_holidays}


def approve_leave_request(request_id: int, admin_note: str = ""):
    with get_db() as conn:
        with get_dict_cursor(conn) as cur:
            cur.execute(
                """
                SELECT lr.*, e.full_name
                FROM leave_requests lr
                JOIN employees e ON e.id = lr.employee_id
                WHERE lr.id = %s;
                """,
                (request_id,),
            )
            req = cur.fetchone()
            if not req or req["status"] != "pending":
                return None

        added, skipped_holidays = add_leave_range(
            employee_id=req["employee_id"],
            start_date=req["start_date"],
            end_date=req["end_date"],
            skip_sunday=bool(req["skip_sunday"]),
            note=req["note"] or "Onaylanan izin talebi",
        )

        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE leave_requests
                SET status = 'approved', admin_note = %s, reviewed_at = %s
                WHERE id = %s;
                """,
                (admin_note.strip(), datetime.now(), request_id),
            )
        conn.commit()
    return {"request": req, "added": added, "skipped_holidays": skipped_holidays}
