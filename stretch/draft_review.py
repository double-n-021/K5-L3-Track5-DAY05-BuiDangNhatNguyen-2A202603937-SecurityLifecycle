from lib.contracts import contract_columns, contract_primary_key, enum
from lib.types import Contract


def review(document: dict, orders: Contract, customers: Contract) -> list[str]:
    """Compare an LLM-drafted ODCS document against canonical orders and customers contracts."""
    issues: list[str] = []
    draft_contract = Contract(document, "")
    draft_cols = contract_columns(draft_contract)
    order_cols = contract_columns(orders)
    cust_cols = contract_columns(customers)

    phone_cls = draft_cols.get("phone", {}).get("classification")
    if phone_cls != cust_cols["phone"].get("classification"):
        issues.append("PHONE_CLASSIFICATION")

    amt_req = bool(draft_cols.get("amount_vnd", {}).get("required"))
    if "amount_vnd" not in draft_cols or amt_req != bool(order_cols["amount_vnd"].get("required")):
        issues.append("AMOUNT_REQUIRED")

    draft_status_enum = enum(draft_cols.get("status", {}))
    order_status_enum = enum(order_cols["status"])
    if ("status" not in draft_cols or draft_status_enum is None
            or set(draft_status_enum) != set(order_status_enum or [])):
        issues.append("STATUS_ENUM")

    if contract_primary_key(draft_contract) != contract_primary_key(orders):
        issues.append("PRIMARY_KEY")

    return issues
