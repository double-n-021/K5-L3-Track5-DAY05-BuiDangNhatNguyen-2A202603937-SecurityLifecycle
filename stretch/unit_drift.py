import statistics


def _extract_unit(prop: dict) -> str | None:
    for item in prop.get("customProperties", []) or []:
        if isinstance(item, dict) and item.get("property") == "unit":
            return item.get("value")
    return None


def classify_unit_change(base_props: list, candidate_props: list) -> list:
    """Detect unit changes in ODCS customProperties across shared columns as major changes."""
    old = {p["name"]: p for p in base_props}
    new = {p["name"]: p for p in candidate_props}
    changes: list[dict] = []
    for name in sorted(old.keys() & new.keys()):
        old_unit = _extract_unit(old[name])
        new_unit = _extract_unit(new[name])
        if old_unit != new_unit:
            changes.append({
                "column": name,
                "from": old_unit,
                "to": new_unit,
                "change": "major",
            })
    return changes


def unit_drift_check(baseline: list, observed: list, low: float = 0.5, high: float = 2.0) -> dict:
    """Compare observed median against baseline median to detect unit drift."""
    if not baseline or not observed:
        return {"median_ratio": None, "action": "NO_DATA"}
    med_base = statistics.median(baseline)
    if med_base == 0:
        return {"median_ratio": None, "action": "NO_DATA"}
    med_obs = statistics.median(observed)
    ratio = round(med_obs / med_base, 3)
    action = "PASS" if low <= ratio <= high else "BLOCK"
    return {"median_ratio": ratio, "action": action}
