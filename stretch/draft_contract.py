import argparse
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review

_FENCE = re.compile(r"\A\s*```(?:ya?ml)?\s*\n?(.*?)\n?\s*```\s*\Z", re.DOTALL | re.IGNORECASE)


def run(out: Path) -> list[str]:
    """Draft an ODCS contract from sanitized samples and review it against canonical contracts."""
    raw_rows = read_jsonl(DATA / "integration/order_events.jsonl")[:50]
    sanitized_samples = []
    for item in raw_rows:
        after = item.get("after") if isinstance(item, dict) else None
        if isinstance(after, dict):
            sanitized_samples.append({
                k: after.get(k)
                for k in ("order_id", "customer_id", "status", "amount_vnd", "currency", "event_at")
            })

    prompt = (
        "Draft an ODCS v3.2.0 DataContract YAML for orders based on these sanitized sample rows:\n"
        + canonical(sanitized_samples[:10])
    )
    reply = draft([{"role": "user", "content": prompt}], out)
    cleaned = _FENCE.sub(r"\1", reply.strip())

    stretch_dir = out / "stretch"
    write_text(stretch_dir / "draft.odcs.yaml", cleaned + "\n")

    issues: list[str]
    try:
        doc = yaml.safe_load(cleaned)
        if (not isinstance(doc, dict) or not isinstance(doc.get("schema"), list)
                or not doc["schema"] or not isinstance(doc["schema"][0], dict)
                or not isinstance(doc["schema"][0].get("properties"), list)):
            issues = ["INVALID_DRAFT"]
        else:
            orders = load_contract(CONTRACTS / "orders.odcs.yaml")
            customers = load_contract(CONTRACTS / "customers.odcs.yaml")
            issues = review(doc, orders, customers)
    except Exception:
        issues = ["INVALID_DRAFT"]

    write_json(stretch_dir / "draft_review.json", {"issues": issues})
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
