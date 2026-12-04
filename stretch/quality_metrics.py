"""S13: xuất kết quả chất lượng thành metric Prometheus (Track 5 / Module 6: Prometheus + Grafana)."""
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from lib.clock import parse_utc

ACTION_LEVEL = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _labels(dimension: str, rule_id: str) -> str:
    return f'{{dimension="{_escape_label(dimension)}",rule_id="{_escape_label(rule_id)}"}}'


def render_metrics(rules: list, batch_action: str, finished_at: str) -> str:
    """Render Prometheus text exposition 0.0.4 metrics for rule quality and batch action."""
    if batch_action not in ACTION_LEVEL:
        raise ValueError(f"batch_action không hợp lệ: {batch_action}")

    ordered_rules = sorted(rules, key=lambda r: r["rule_id"])
    lines: list[str] = []

    lines.append("# HELP n20_quality_rule_pass_ratio Rule pass ratio in [0, 1].")
    lines.append("# TYPE n20_quality_rule_pass_ratio gauge")
    for r in ordered_rules:
        if r.get("pass_rate") is None:
            continue
        ratio = round(r["pass_rate"] / 100.0, 4)
        lines.append(f'n20_quality_rule_pass_ratio{_labels(r["dimension"], r["rule_id"])} {ratio}')

    lines.append("# HELP n20_quality_rule_eligible_rows Eligible row count per rule.")
    lines.append("# TYPE n20_quality_rule_eligible_rows gauge")
    for r in ordered_rules:
        lines.append(
            f'n20_quality_rule_eligible_rows{_labels(r["dimension"], r["rule_id"])} {r["eligible_count"]}'
        )

    lines.append("# HELP n20_quality_batch_action_level Batch action severity level (0=PASS..3=HOLD).")
    lines.append("# TYPE n20_quality_batch_action_level gauge")
    lines.append(f"n20_quality_batch_action_level {ACTION_LEVEL[batch_action]}")

    if batch_action in ("PASS", "WARN"):
        epoch = int(parse_utc(finished_at).timestamp())
        lines.append(
            "# HELP n20_quality_last_success_timestamp_seconds Unix timestamp of last PASS or WARN batch."
        )
        lines.append("# TYPE n20_quality_last_success_timestamp_seconds gauge")
        lines.append(f"n20_quality_last_success_timestamp_seconds {epoch}")

    return "\n".join(lines) + "\n"


def push_metrics(text: str, gateway_url: str, job: str = "n20_quality") -> int:
    """Push rendered exposition text to a local Pushgateway bound to 127.0.0.1."""
    parsed = urlsplit(gateway_url)
    if parsed.hostname != "127.0.0.1":
        raise ValueError("Chỉ cho phép đẩy metric tới 127.0.0.1")
    url = gateway_url.rstrip("/") + f"/metrics/job/{job}"
    req = Request(
        url,
        data=text.encode("utf-8"),
        method="PUT",
        headers={"Content-Type": "text/plain; version=0.0.4"},
    )
    with urlopen(req, timeout=10) as resp:
        return resp.status
