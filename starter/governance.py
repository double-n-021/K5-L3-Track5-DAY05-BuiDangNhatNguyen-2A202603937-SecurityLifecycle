import re

from lib.types import (AccessRequest, Classification, Decision, GatewayConnection,
                       PiiSpan, PiiType, Principal)
from lib.vn_codes import PROVINCE_CODES

_EMAIL = r"[A-Za-z0-9!#$%&'*+/=?^_\x60{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_\x60{|}~-]+)*@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*\.[A-Za-z]{2,63}"
_PHONE = r"(?:\+84|0)[ .-]?(?:[35789](?:[ .-]?\d){8})"
_NATIONAL_ID = r"\d{12}"

_EMAIL_EXACT = re.compile(_EMAIL)
_PHONE_EXACT = re.compile(_PHONE)
_NATIONAL_ID_EXACT = re.compile(_NATIONAL_ID)

_SPAN_PATTERN = re.compile(
    rf"(?P<EMAIL>(?<![\w.@]){_EMAIL}(?![\w@-]))"
    rf"|(?P<PHONE>(?<![\w.+-]){_PHONE}(?!(?:\w|[ .-]\d)))"
    rf"|(?P<NATIONAL_ID>(?<![\w.-]){_NATIONAL_ID}(?!(?:\w|[ .-]\d)))"
)

_QUERY = ("SELECT order_id, region, order_status, amount_vnd, masked_email, delivery_note "
          "FROM serving.orders_agent WHERE region = ? ORDER BY order_id")


def detect_pii(value: str | None) -> PiiType | None:
    """Detect whether an entire trimmed string is an EMAIL, PHONE, or NATIONAL_ID."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if _EMAIL_EXACT.fullmatch(text):
        return "EMAIL"
    if _PHONE_EXACT.fullmatch(text):
        return "PHONE"
    if _NATIONAL_ID_EXACT.fullmatch(text) and text[:3] in PROVINCE_CODES:
        return "NATIONAL_ID"
    return None


def find_pii_spans(text: str) -> list[PiiSpan]:
    """Find non-overlapping standalone PII spans (EMAIL, PHONE, NATIONAL_ID) in free text."""
    if not text:
        return []
    spans: list[PiiSpan] = []
    for match in _SPAN_PATTERN.finditer(text):
        kind = match.lastgroup
        if kind == "NATIONAL_ID" and match.group(0)[:3] not in PROVINCE_CODES:
            continue
        if kind in ("EMAIL", "PHONE", "NATIONAL_ID"):
            spans.append(PiiSpan(match.start(), match.end(), kind))
    return spans


def classify_columns(samples: dict[str, list[str | None]],
                     threshold: float = 0.8) -> dict[str, Classification]:
    """Classify sampled columns as restricted or internal based on PII detection ratio."""
    result: dict[str, Classification] = {}
    for col, values in samples.items():
        non_empty = [v for v in values if isinstance(v, str) and v.strip()]
        if not non_empty:
            result[col] = "restricted"
            continue
        pii_count = sum(1 for v in non_empty if detect_pii(v) is not None)
        result[col] = "restricted" if pii_count / len(non_empty) >= threshold else "internal"
    return result


def decide(principal: Principal | None, request: AccessRequest) -> Decision:
    """Policy Decision Point (default deny) evaluating principal, role, action, resource, and region."""
    if principal is None or principal.principal_id != request.principal_id:
        return Decision(False, "UNKNOWN_PRINCIPAL")
    if principal.role != "agent":
        return Decision(False, "ROLE_DENIED")
    if request.action != "read":
        return Decision(False, "ACTION_DENIED")
    if request.resource != "orders_agent":
        return Decision(False, "RESOURCE_DENIED")
    if not principal.region or not request.region or request.region != principal.region:
        return Decision(False, "REGION_DENIED")
    return Decision(True, "ALLOW_REGION", principal.region)


def read_orders(con: GatewayConnection, decision: Decision) -> list[dict]:
    """Policy Enforcement Point executing parameterized SQL only when Decision allows."""
    if not decision.allow or not decision.region:
        return []
    cursor = con.execute(_QUERY, [decision.region])
    cols = [col[0] for col in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]
