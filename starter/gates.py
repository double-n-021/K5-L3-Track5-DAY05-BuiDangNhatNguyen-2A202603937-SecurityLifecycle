from datetime import datetime

from duckdb import DuckDBPyConnection

from lib.clock import parse_utc
from lib.db import compare_groups, compare_orders
from lib.silver_rules import group_by_key
from lib.types import DedupResult, Event, GateResult

_MAX_BIGINT = 2**63


def validate_envelope(raw: object) -> str | None:
    """Validate CDC envelope structure and field types at Bronze."""
    if not isinstance(raw, dict) or raw.get("op") not in ("c", "u"):
        return "BAD_OP"
    after = raw.get("after")
    if not isinstance(after, dict):
        return "MISSING_AFTER"
    source = raw.get("source")
    if not isinstance(source, dict):
        return "MISSING_SOURCE"

    order_id = after.get("order_id")
    if not isinstance(order_id, str) or not order_id.strip():
        return "EMPTY_ORDER_ID"

    source_seq = source.get("source_seq")
    if type(source_seq) is not int or source_seq < 0 or source_seq >= _MAX_BIGINT:
        return "BAD_SOURCE_SEQ"

    try:
        parse_utc(after.get("event_at"))
        parse_utc(raw.get("ingest_ts"))
    except ValueError:
        return "BAD_TIMESTAMP"

    ingest_id = raw.get("ingest_id")
    if not isinstance(ingest_id, str) or not ingest_id.strip():
        return "BAD_INGEST_ID"

    return None


def deduplicate(events: list[Event]) -> DedupResult:
    """Deduplicate replay events and quarantine payload conflicts per source key."""
    kept: list[Event] = []
    replayed_ids: list[str] = []
    quarantined_ids: list[str] = []

    for _, group in sorted(group_by_key(events).items()):
        ordered = sorted(group, key=lambda ev: (ev.ingest_ts, ev.ingest_id))
        payloads = {ev.payload for ev in ordered}
        if len(payloads) > 1:
            quarantined_ids.extend(ev.ingest_id for ev in ordered)
        else:
            kept.append(ordered[0])
            replayed_ids.extend(ev.ingest_id for ev in ordered[1:])

    return DedupResult(
        kept=kept,
        replayed_ids=sorted(replayed_ids),
        quarantined_ids=sorted(quarantined_ids),
    )


def reconcile(con: DuckDBPyConnection, candidate_id: str, cutoff: datetime) -> GateResult:
    """Reconcile Gold candidate against Silver at cutoff and decide PUBLISH or HOLD."""
    upstream_hold, silver_count, group_diffs = compare_groups(con, candidate_id, cutoff)
    if upstream_hold:
        return GateResult("HOLD", "UPSTREAM_HOLD")
    if silver_count == 0:
        return GateResult("HOLD", "EMPTY_SILVER")
    if group_diffs:
        order_diffs = compare_orders(con, candidate_id, cutoff)
        return GateResult("HOLD", "GROUP_MISMATCH", group_diffs=group_diffs, order_diffs=order_diffs)
    return GateResult("PUBLISH", "RECONCILED")
