from datetime import date, datetime, timedelta
import holidays

TR_ALPHABET = {
    "a": 1, "b": 2, "c": 3, "ç": 4, "d": 5, "e": 6, "f": 7, "g": 8, "ğ": 9,
    "h": 10, "ı": 11, "i": 12, "İ": 12, "j": 13, "k": 14, "l": 15, "m": 16,
    "n": 17, "o": 18, "ö": 19, "p": 20, "r": 21, "s": 22, "ş": 23, "t": 24,
    "u": 25, "ü": 26, "v": 27, "y": 28, "z": 29,
}

DAY_NAMES = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
SHORT_DAY_NAMES = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def tr_sort_key(name: str):
    if not name:
        return []
    key = []
    for ch in name.strip():
        lower_ch = "i" if ch in ("I", "İ") else ch.lower()
        key.append(TR_ALPHABET.get(lower_ch, 100 + ord(lower_ch)))
    key.append(name.lower())
    return key


def format_tr_date(value) -> str:
    if not value:
        return ""
    if isinstance(value, str):
        value = datetime.strptime(value, "%Y-%m-%d").date()
    return value.strftime("%d/%m/%Y")


def get_tr_holidays(years: list[int]):
    return holidays.country_holidays("TR", years=years, language="tr")


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(month=2, day=28, year=d.year + years)


def get_accrual_on_date(hire_date: date, check_date: date) -> int:
    if check_date <= hire_date:
        return 0
    years_diff = check_date.year - hire_date.year
    if years_diff >= 1 and add_years(hire_date, years_diff) == check_date:
        return 20 if years_diff >= 5 else 15
    return 0


def get_next_accrual_info(hire_date: date, as_of: date) -> dict:
    year = 1
    while True:
        anniversary = add_years(hire_date, year)
        if anniversary > as_of:
            days = 20 if year >= 5 else 15
            return {"date": anniversary, "days": days, "year_no": year}
        year += 1


def calculate_earned_days(hire_date: date, carried_over: int, as_of: date) -> int:
    if as_of < hire_date:
        return carried_over

    completed_years = 0
    year = 1
    while True:
        anniversary = add_years(hire_date, year)
        if anniversary <= as_of:
            completed_years = year
            year += 1
        else:
            break

    earned = carried_over
    for y in range(1, completed_years + 1):
        earned += 20 if y >= 5 else 15
    return earned


def get_employee_summary(employee: dict, usage_map_for_emp: dict[date, str], as_of: date) -> dict:
    hire_date = employee["hire_date"]
    carried = employee["carried_over_days"] or 0
    earned = calculate_earned_days(hire_date, carried, as_of)
    used_up_to_date = sum(1 for d in usage_map_for_emp.keys() if d <= as_of)
    remaining = earned - used_up_to_date
    next_accrual = get_next_accrual_info(hire_date, as_of)
    return {
        "earned": earned,
        "used": used_up_to_date,
        "remaining": remaining,
        "next_accrual": next_accrual,
    }


def get_used_leaves_list(usage_map_for_emp: dict[date, str]) -> list[dict]:
    items = []
    for d in sorted(usage_map_for_emp.keys(), reverse=True):
        items.append({
            "date": d,
            "day_name": DAY_NAMES[d.weekday()],
            "note": usage_map_for_emp[d],
        })
    return items


def count_applicable_leave_days(
    start_date: date,
    end_date: date,
    skip_sunday: bool = True,
    existing_dates: set[date] | None = None,
) -> dict:
    if end_date < start_date:
        return {
            "applicable_days": 0,
            "skipped_holidays": 0,
            "skipped_sundays": 0,
            "already_used": 0,
        }

    years = list(range(start_date.year, end_date.year + 1))
    tr_holidays = get_tr_holidays(years)
    existing = existing_dates or set()

    cur = start_date
    applicable = 0
    skipped_holidays = 0
    skipped_sundays = 0
    already_used = 0

    while cur <= end_date:
        if cur in tr_holidays:
            skipped_holidays += 1
        elif skip_sunday and cur.weekday() == 6:
            skipped_sundays += 1
        elif cur in existing:
            already_used += 1
        else:
            applicable += 1
        cur += timedelta(days=1)

    return {
        "applicable_days": applicable,
        "skipped_holidays": skipped_holidays,
        "skipped_sundays": skipped_sundays,
        "already_used": already_used,
    }


def get_daily_ledger(employee: dict, usage_map_for_emp: dict[date, str], start_date: date, end_date: date) -> list[dict]:
    years = list(range(start_date.year, end_date.year + 1))
    tr_holidays = get_tr_holidays(years)

    rows = []
    cur = start_date
    carried = employee["carried_over_days"] or 0
    used_dates_set = set(usage_map_for_emp.keys())

    while cur <= end_date:
        earned = calculate_earned_days(employee["hire_date"], carried, cur)
        used_so_far = sum(1 for d in used_dates_set if d <= cur)
        is_used = cur in used_dates_set
        leave_note = usage_map_for_emp.get(cur, "")
        accrual_today = get_accrual_on_date(employee["hire_date"], cur)
        holiday_name = tr_holidays.get(cur)
        is_sunday = cur.weekday() == 6
        balance = earned - used_so_far

        rows.append({
            "date": cur,
            "day_name": SHORT_DAY_NAMES[cur.weekday()],
            "is_used": is_used,
            "leave_note": leave_note,
            "accrual_today": accrual_today,
            "holiday_name": holiday_name,
            "is_sunday": is_sunday,
            "earned": earned,
            "used_so_far": used_so_far,
            "balance": balance,
        })
        cur += timedelta(days=1)
    return rows
