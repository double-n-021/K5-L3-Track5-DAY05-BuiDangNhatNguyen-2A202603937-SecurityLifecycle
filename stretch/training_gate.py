from collections import defaultdict

from lib.clock import parse_utc


def check_training(rows):
    """Detect temporal leakage (available_at > prediction_at) and cross-split order overlap."""
    future_features: set[str] = set()
    splits_by_order: dict[str, set[str]] = defaultdict(set)

    for row in rows:
        if parse_utc(row["available_at"]) > parse_utc(row["prediction_at"]):
            future_features.add(row["feature_id"])
        splits_by_order[row["order_id"]].add(row["split"])

    overlap_orders = sorted(oid for oid, splits in splits_by_order.items() if len(splits) > 1)
    sorted_future = sorted(future_features)
    decision = "HOLD" if (sorted_future or overlap_orders) else "PASS"
    return {
        "decision": decision,
        "future_features": sorted_future,
        "overlap_orders": overlap_orders,
    }
