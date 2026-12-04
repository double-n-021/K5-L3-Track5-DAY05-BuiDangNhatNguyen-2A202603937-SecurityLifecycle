from datetime import timedelta

from lib.clock import parse_utc, utc


def validate_raci(change_raci: dict) -> dict:
    """Validate that a RACI mapping has exactly one Accountable (A) and at least one Responsible (R)."""
    a_roles = [role for role, code in change_raci.items() if code == "A"]
    r_roles = [role for role, code in change_raci.items() if code == "R"]
    valid = len(a_roles) == 1 and len(r_roles) >= 1
    return {
        "valid": valid,
        "accountable": a_roles[0] if len(a_roles) == 1 else None,
    }


def escalation_decision(incident: dict, charter: dict) -> dict:
    """Compute incident escalation decision, SLA deadline, and notification list from charter."""
    severity = incident.get("severity")
    esc_map = {row["severity"]: row for row in charter.get("escalation", [])}
    if severity not in esc_map:
        raise ValueError(f"Severity không tồn tại trong charter: {severity}")
    rule = esc_map[severity]

    detected_at = parse_utc(incident["detected_at"])
    respond_by = utc(detected_at + timedelta(minutes=rule["respond_minutes"]))

    inc_cols = set(incident.get("columns", []))
    notify = sorted(
        consumer["id"]
        for consumer in charter.get("consumers", [])
        if set(consumer.get("columns", [])) & inc_cols
    )
    consulted = sorted(
        role for role, code in charter.get("change_raci", {}).items() if code == "C"
    )
    return {
        "incident_id": incident["id"],
        "decider": rule["decider"],
        "exception_approver": rule["exception_approver"],
        "respond_by": respond_by,
        "notify": notify,
        "consulted": consulted,
        "evidence": [
            "results/gate.json",
            "results/ci/summary.json",
            "results/lineage/full/events.jsonl",
        ],
    }
