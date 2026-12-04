"""S14: lưu giữ dữ liệu (retention) và hạn xử lý yêu cầu của chủ thể dữ liệu."""
from datetime import datetime, timedelta

from lib.clock import parse_utc, utc

BREACH_MIN_YEARS = 5
UNIT_DAYS = {"d": 1, "day": 1, "days": 1, "y": 365, "year": 365, "years": 365}
DSAR_RULES = {
    "withdraw": (15, 15), "restrict": (15, 15), "object": (15, 15),
    "access": (10, 10), "rectify": (10, 10),
    "delete": (20, 20),
    "protect": (15, 15),
}


def contract_retention_days(contract: dict) -> dict:
    """Extract retention slaProperties from an ODCS 3.2.0 contract in days (1y = 365d)."""
    result: dict[str, int] = {}
    for prop in contract.get("slaProperties", []) or []:
        if prop.get("property") != "retention":
            continue
        unit = str(prop.get("unit", "")).strip().lower()
        if unit not in UNIT_DAYS:
            raise ValueError(f"Đơn vị retention không hỗ trợ: {unit}")
        element = prop.get("element") or "*"
        result[element] = int(prop["value"]) * UNIT_DAYS[unit]
    return result


def _add_years(dt: datetime, years: int) -> datetime:
    try:
        return dt.replace(year=dt.year + years)
    except ValueError:
        # Feb 29 in a leap year falls back to Feb 28 on a non-leap target year.
        return dt.replace(year=dt.year + years, day=28)


def retention_plan(assets: list, now: str) -> list:
    """Evaluate retention actions (keep, purge, retain_legal_hold, policy_violation) per asset."""
    now_dt = parse_utc(now)
    plan: list[dict] = []

    for asset in sorted(assets, key=lambda a: a["id"]):
        aid = asset["id"]
        kind = asset["kind"]
        ret_days = asset.get("retention_days")

        if kind == "aggregate" and ret_days is None:
            plan.append({"id": aid, "action": "keep", "expires_at": None})
            continue

        if kind == "personal":
            if ret_days is None:
                plan.append({"id": aid, "action": "policy_violation", "expires_at": None})
                continue
            exp_dt = parse_utc(asset["created_at"]) + timedelta(days=int(ret_days))
        elif kind == "breach_record":
            rem_raw = asset.get("remediated_at")
            if ret_days is None or not rem_raw:
                plan.append({"id": aid, "action": "policy_violation", "expires_at": None})
                continue
            rem_dt = parse_utc(rem_raw)
            exp_dt = rem_dt + timedelta(days=int(ret_days))
            if exp_dt < _add_years(rem_dt, BREACH_MIN_YEARS):
                plan.append({"id": aid, "action": "policy_violation", "expires_at": None})
                continue
        else:
            if ret_days is None:
                plan.append({"id": aid, "action": "policy_violation", "expires_at": None})
                continue
            exp_dt = parse_utc(asset["created_at"]) + timedelta(days=int(ret_days))

        if exp_dt > now_dt:
            action = "keep"
        elif asset.get("legal_hold"):
            action = "retain_legal_hold"
        else:
            action = "purge"
        plan.append({"id": aid, "action": action, "expires_at": utc(exp_dt)})

    return plan


def dsar_deadlines(request_type: str, received_at: str, holidays: list | None = None,
                   extended: bool = False) -> dict:
    """Calculate Decree 356/2025/ND-CP Art. 5 DSAR response (2 business days) and completion deadlines."""
    if request_type not in DSAR_RULES:
        raise ValueError(f"Loại yêu cầu DSAR không hợp lệ: {request_type}")

    start = parse_utc(received_at)
    holiday_set = set(holidays or [])

    current = start
    biz_days = 0
    while biz_days < 2:
        current += timedelta(days=1)
        if current.weekday() < 5 and current.date().isoformat() not in holiday_set:
            biz_days += 1

    base_days, ext_days = DSAR_RULES[request_type]
    total_days = base_days + (ext_days if extended else 0)
    complete_dt = start + timedelta(days=total_days)

    return {
        "respond_by": utc(current),
        "complete_by": utc(complete_dt),
    }
