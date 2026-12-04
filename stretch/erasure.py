from collections import defaultdict, deque

from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.clock import parse_utc, utc


def erasure_plan(assets, source, *, effective_date):
    """Build BFS erasure plan and audit records across lineage-derived assets."""
    eff_iso = utc(parse_utc(effective_date))
    by_id = {asset["id"]: asset for asset in assets}
    children: dict[str, list[str]] = defaultdict(list)
    for asset in assets:
        for parent_id in asset.get("parent_ids", []):
            children[parent_id].append(asset["id"])

    actions: list[dict] = []
    audit: list[dict] = []
    visited = {source}
    queue = deque([source])

    while queue:
        asset_id = queue.popleft()
        asset = by_id.get(asset_id)
        if asset is not None and asset.get("contains_customer_id", True):
            owner = asset.get("owner")
            if not owner:
                action, reason_code = "escalate", "MISSING_OWNER"
            elif asset.get("legal_hold"):
                action, reason_code = "retain_legal_hold", "LEGAL_HOLD"
            else:
                action, reason_code = "delete", "ERASURE_REQUEST"

            entry = {
                "asset_id": asset_id,
                "action": action,
                "reason_code": reason_code,
                "effective_date": eff_iso,
                "owner": owner,
            }
            actions.append(entry)
            audit.append({"event": "ERASURE_PLANNED", **entry})

        for child_id in sorted(children.get(asset_id, [])):
            if child_id not in visited:
                visited.add(child_id)
                queue.append(child_id)

    return {"actions": actions, "audit": audit}


if __name__ == "__main__":
    import argparse
    from lib.io import read_json, write_json
    from lib.paths import FIXTURES, RESULTS

    parser = argparse.ArgumentParser(description="Lập kế hoạch xóa dữ liệu theo lineage")
    parser.add_argument("--graph", type=Path, default=FIXTURES / "s8/asset_graph.json")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch/erasure_plan.json")
    args = parser.parse_args()
    graph = read_json(args.graph)
    write_json(args.out, erasure_plan(graph["assets"], graph["source"],
                                    effective_date=graph["effective_date"]))
