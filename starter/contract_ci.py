from typing import Literal

from lib.contracts import (contract_columns, contract_primary_key, enum, fixture_valid, logical_type,
                           migration_matches, valid_contract, version)
from lib.types import Approval, Change, CiResult, Contract, Migration, Ownership


def classify_changes(base: Contract, proposed: Contract) -> list[Change]:
    """Classify schema and metadata changes between base and proposed ODCS contracts."""
    old, new = contract_columns(base), contract_columns(proposed)
    changes: list[Change] = []

    for field in sorted(old.keys() - new.keys()):
        changes.append(Change(field, "REMOVE", "BREAKING", old[field]))
    for field in sorted(new.keys() - old.keys()):
        classification = "BREAKING" if new[field].get("required") else "COMPATIBLE"
        changes.append(Change(field, "ADD", classification, after=new[field]))

    for field in sorted(old.keys() & new.keys()):
        o, n = old[field], new[field]
        ot, nt = logical_type(o), logical_type(n)
        if ot != nt:
            cls = "COMPATIBLE" if (ot, nt) == ("int", "bigint") else "BREAKING"
            changes.append(Change(field, "TYPE", cls, ot, nt))

        oreq, nreq = bool(o.get("required")), bool(n.get("required"))
        if oreq != nreq:
            cls = "BREAKING" if nreq else "COMPATIBLE"
            changes.append(Change(field, "REQUIRED", cls, oreq, nreq))

        oe, ne = enum(o), enum(n)
        if oe != ne:
            if ne is None or (oe is not None and set(oe) <= set(ne)):
                cls = "COMPATIBLE"
            else:
                cls = "BREAKING"
            changes.append(Change(field, "ENUM", cls, oe, ne))

        oc, nc = o.get("classification"), n.get("classification")
        if oc != nc:
            changes.append(Change(field, "CLASSIFICATION", "COMPATIBLE", oc, nc))

        od, nd = o.get("description"), n.get("description")
        if od != nd:
            changes.append(Change(field, "DESCRIPTION", "COMPATIBLE", od, nd))

    opk, npk = contract_primary_key(base), contract_primary_key(proposed)
    if opk != npk:
        changes.append(Change("primaryKey", "PRIMARY_KEY", "BREAKING", opk, npk))

    return changes


def required_bump(changes: list[Change]) -> Literal["major", "minor", "patch"]:
    """Determine minimum semantic version bump required by a list of changes."""
    if any(c.classification == "BREAKING" for c in changes):
        return "major"
    if any(c.kind in {"ADD", "TYPE", "REQUIRED", "ENUM", "CLASSIFICATION"} for c in changes):
        return "minor"
    return "patch"


def contract_gate(base: Contract, proposed: Contract, migration: Migration | None,
                  trusted_approvals: list[Approval], ownership: Ownership,
                  rows: list[dict[str, object]]) -> CiResult:
    """Evaluate contract compatibility, version bump, consumer approvals, migration, and fixture."""
    if (not valid_contract(base) or not valid_contract(proposed)
            or base.document["id"] != proposed.document["id"]):
        return CiResult("BLOCK", "INVALID_CONTRACT")

    changes = classify_changes(base, proposed)
    bump = required_bump(changes)
    bmaj, bmin, bpat = version(base)
    pmaj, pmin, ppat = version(proposed)

    if bump == "major" and pmaj <= bmaj:
        return CiResult("BLOCK", "BREAKING_REQUIRES_MAJOR", "SKIPPED", changes)

    if bump == "minor":
        version_ok = pmaj > bmaj or (pmaj == bmaj and pmin > bmin)
    elif bump == "major":
        version_ok = pmaj > bmaj
    else:
        version_ok = (pmaj, pmin, ppat) > (bmaj, bmin, bpat)

    if not version_ok:
        return CiResult("BLOCK", "VERSION_BUMP_TOO_SMALL", "SKIPPED", changes)

    major_bumped = pmaj > bmaj
    if major_bumped:
        target_version = proposed.document["version"]
        approved_consumers = {
            a.consumer_id
            for a in trusted_approvals
            if a.to_version == target_version and a.candidate_sha256 == proposed.sha256
        }
        if not ownership.required_consumers <= approved_consumers:
            return CiResult("BLOCK", "MISSING_CONSUMER_APPROVAL", "SKIPPED", changes)
        if not migration_matches(base, proposed, migration):
            return CiResult("BLOCK", "MIGRATION_MISMATCH", "SKIPPED", changes)

    if not fixture_valid(proposed, rows, migration if major_bumped else None):
        return CiResult("BLOCK", "FIXTURE_FAILED", "FAIL", changes)

    reason = "MIGRATION_VERIFIED" if major_bumped else "COMPATIBLE_CHANGE"
    return CiResult("PASS", reason, "PASS", changes)
