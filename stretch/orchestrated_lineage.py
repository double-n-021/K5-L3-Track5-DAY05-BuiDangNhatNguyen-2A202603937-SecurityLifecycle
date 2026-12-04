"""S11: lineage cấp orchestrator. Mô phỏng sự kiện mà provider OpenLineage của Airflow 3 phát ra."""
from datetime import timedelta

from lib.clock import parse_utc, run_id, utc
from lib.runevent import dataset, to_wire
from lib.types import DatasetRef, RunContext
from stretch.ol_facets import JOB_TYPE_SCHEMA, NAMESPACE, PARENT_SCHEMA, PRODUCER


def _job_type_facet(job_type: str) -> dict:
    return {
        "_producer": PRODUCER,
        "_schemaURL": JOB_TYPE_SCHEMA,
        "processingType": "BATCH",
        "integration": "AIRFLOW",
        "jobType": job_type,
    }


def _parent_facet(dag_id: str, dag_run_id: str) -> dict:
    return {
        "_producer": PRODUCER,
        "_schemaURL": PARENT_SCHEMA,
        "run": {"runId": dag_run_id},
        "job": {"namespace": NAMESPACE, "name": dag_id},
        "root": {
            "run": {"runId": dag_run_id},
            "job": {"namespace": NAMESPACE, "name": dag_id},
        },
    }


def _make_event(run_uuid: str, job_name: str, event_dt, event_type: str,
                inputs: list[str], outputs: list[str], job_type: str,
                parent: dict | None = None) -> dict:
    ctx = RunContext(run_id=run_uuid, job_name=job_name, event_time=event_dt)
    in_refs = [dataset(DatasetRef(NAMESPACE, name)) for name in inputs]
    out_refs = [dataset(DatasetRef(NAMESPACE, name)) for name in outputs]
    ev = to_wire(ctx, event_type, in_refs, out_refs)
    ev["job"]["facets"]["jobType"] = _job_type_facet(job_type)
    if parent is not None:
        ev["run"]["facets"]["parent"] = parent
    return ev


def dag_run_events(dag_id: str, logical_date: str, tasks: list, failed_task: str | None = None) -> list:
    """Generate deterministic OpenLineage 2-0-2 events for an Airflow DAG and its tasks."""
    base_dt = parse_utc(logical_date)
    batch = f"{dag_id}/{logical_date}"
    dag_run_uuid = run_id(batch, dag_id)
    parent = _parent_facet(dag_id, dag_run_uuid)

    events: list[dict] = []
    idx = 0
    events.append(_make_event(
        dag_run_uuid, dag_id, base_dt + timedelta(seconds=idx),
        "START", [], [], "DAG",
    ))
    idx += 1

    dag_failed = False
    for task in tasks:
        task_id = task["task_id"]
        task_job = f"{dag_id}.{task_id}"
        task_run_uuid = run_id(batch, task_job)
        t_inputs = list(task.get("inputs", []))
        t_outputs = list(task.get("outputs", []))

        events.append(_make_event(
            task_run_uuid, task_job, base_dt + timedelta(seconds=idx),
            "START", t_inputs, [], "TASK", parent=parent,
        ))
        idx += 1

        if failed_task == task_id:
            events.append(_make_event(
                task_run_uuid, task_job, base_dt + timedelta(seconds=idx),
                "FAIL", t_inputs, [], "TASK", parent=parent,
            ))
            idx += 1
            dag_failed = True
            break

        events.append(_make_event(
            task_run_uuid, task_job, base_dt + timedelta(seconds=idx),
            "COMPLETE", t_inputs, t_outputs, "TASK", parent=parent,
        ))
        idx += 1

    events.append(_make_event(
        dag_run_uuid, dag_id, base_dt + timedelta(seconds=idx),
        "FAIL" if dag_failed else "COMPLETE", [], [], "DAG",
    ))
    return events


def derive_task_graph(events: list) -> list:
    """Derive dataset-handoff task dependencies across COMPLETE task events sharing a DAG run."""
    by_dag: dict[str, list[dict]] = {}
    for ev in events:
        if ev.get("eventType") != "COMPLETE":
            continue
        parent = ev.get("run", {}).get("facets", {}).get("parent")
        if not parent:
            continue
        dag_run_id = parent["run"]["runId"]
        by_dag.setdefault(dag_run_id, []).append(ev)

    edges: set[tuple[str, str, str]] = set()
    for task_events in by_dag.values():
        for up in task_events:
            up_job = up["job"]["name"]
            up_outputs = {ds["name"] for ds in up.get("outputs", [])}
            if not up_outputs:
                continue
            for down in task_events:
                down_job = down["job"]["name"]
                if up_job == down_job:
                    continue
                down_inputs = {ds["name"] for ds in down.get("inputs", [])}
                for ds_name in up_outputs & down_inputs:
                    edges.add((up_job, down_job, ds_name))

    return [
        {"upstream": u, "downstream": d, "dataset": ds}
        for u, d, ds in sorted(edges)
    ]
