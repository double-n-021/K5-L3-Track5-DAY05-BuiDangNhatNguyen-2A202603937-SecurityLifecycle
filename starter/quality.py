from lib.types import BatchAction, RuleResult, RuleSpec

_ACTION_SEVERITY: dict[BatchAction, int] = {
    "PASS": 0,
    "WARN": 1,
    "QUARANTINE": 2,
    "HOLD": 3,
}


def summarize_rule(rule: RuleSpec, eligible_count: int, bad_ids: list[str]) -> RuleResult:
    """Summarize rule pass rate, outcome, and batch action for a scope."""
    unique_bad = sorted(set(bad_ids))
    if eligible_count < 0 or len(unique_bad) > eligible_count:
        raise ValueError("Số ID lỗi phân biệt vượt quá mẫu số hợp lệ")
    if eligible_count == 0:
        no_data_action: BatchAction = "WARN" if rule.severity == "WARN" else "HOLD"
        return RuleResult(
            rule_id=rule.rule_id,
            eligible_count=0,
            bad_ids=[],
            pass_rate=None,
            outcome="NO_DATA",
            severity=rule.severity,
            action=no_data_action,
        )
    good_count = eligible_count - len(unique_bad)
    pass_rate = good_count / eligible_count
    passed = good_count * 100 >= rule.threshold * eligible_count
    outcome = "PASS" if passed else "FAIL"
    action: BatchAction = "PASS" if passed else rule.action
    return RuleResult(
        rule_id=rule.rule_id,
        eligible_count=eligible_count,
        bad_ids=unique_bad,
        pass_rate=pass_rate,
        outcome=outcome,
        severity=rule.severity,
        action=action,
    )


def decide_action(results: list[RuleResult]) -> BatchAction:
    """Return the most severe BatchAction across all rule results in a batch."""
    if not results:
        return "PASS"
    return max((r.action for r in results), key=lambda act: _ACTION_SEVERITY[act])
