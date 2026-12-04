from collections import defaultdict, deque

from lib.clock import parse_utc
from lib.runevent import column_lineage_facet, dataset, to_wire
from lib.types import ColumnEdge, ColumnRef, DatasetRef, ImpactResult, RunContext


def reachable(origin: ColumnRef, edges: set[ColumnEdge]) -> dict[ColumnRef, list[ColumnRef]]:
    """Cấp sẵn: duyệt theo chiều rộng, trả {cột tới được: đường đi từ origin}, kể cả origin."""
    neighbors = defaultdict(list)
    for edge in sorted(edges):
        neighbors[edge.source].append(edge.target)
    visited = {origin: [origin]}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for child in neighbors[node]:
            if child not in visited:
                visited[child] = visited[node] + [child]
                queue.append(child)
    return visited


def build_run_event(context: RunContext, event_type: str, inputs: list[DatasetRef],
                    outputs: list[DatasetRef], column_edges: list[ColumnEdge]) -> dict:
    """Build an OpenLineage 2-0-2 RunEvent with dataset version and columnLineage facets."""
    if event_type not in {"START", "COMPLETE", "FAIL"}:
        raise ValueError("Loại sự kiện lineage chưa được hỗ trợ")
    sources = [dataset(ref) for ref in sorted(inputs)]
    if event_type == "COMPLETE":
        targets = [dataset(ref, column_lineage_facet(ref, column_edges)) for ref in sorted(outputs)]
    else:
        targets = []
    return to_wire(context, event_type, sources, targets)


def trace_impact(events: list[dict], origin: ColumnRef, run_ids: set[str],
                 expected_edges: set[ColumnEdge]) -> ImpactResult:
    """Trace observed and possible column-level impact from valid completed OpenLineage runs."""
    by_run: dict[str, list[dict]] = defaultdict(list)
    for ev in events:
        rid = ev.get("run", {}).get("runId")
        if rid in run_ids:
            by_run[rid].append(ev)

    observed: set[ColumnEdge] = set()
    for rid in sorted(by_run):
        ordered = sorted(by_run[rid], key=lambda e: parse_utc(e["eventTime"]))
        if len(ordered) != 2 or [e.get("eventType") for e in ordered] != ["START", "COMPLETE"]:
            continue
        start_job = (ordered[0].get("job", {}).get("namespace"), ordered[0].get("job", {}).get("name"))
        end_job = (ordered[1].get("job", {}).get("namespace"), ordered[1].get("job", {}).get("name"))
        if start_job != end_job:
            continue
        for out in ordered[1].get("outputs", []):
            t_ns, t_name = out["namespace"], out["name"]
            fields = out.get("facets", {}).get("columnLineage", {}).get("fields", {})
            for t_field, spec in fields.items():
                target_col = ColumnRef(t_ns, t_name, t_field)
                for src in spec.get("inputFields", []):
                    source_col = ColumnRef(src["namespace"], src["name"], src["field"])
                    observed.add(ColumnEdge(source_col, target_col))

    coverage = f"{len(observed & expected_edges)}/{len(expected_edges)}"
    confirmed_paths = reachable(origin, observed)
    possible_paths = reachable(origin, observed | expected_edges)

    impacts: dict[str, str] = {}
    paths: dict[str, list[ColumnRef]] = {}
    for col in sorted(possible_paths):
        if col == origin:
            continue
        key = f"{col.name}/{col.field}"
        if col in confirmed_paths:
            impacts[key] = "CONFIRMED_IMPACT"
            paths[key] = confirmed_paths[col]
        else:
            impacts[key] = "POSSIBLE_IMPACT"
            paths[key] = possible_paths[col]

    return ImpactResult(
        coverage=coverage,
        observed_edges=sorted(observed),
        impacts=impacts,
        paths=paths,
    )
