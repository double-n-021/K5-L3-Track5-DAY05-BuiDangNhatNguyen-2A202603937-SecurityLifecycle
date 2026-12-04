"""S12: nối dataset Gold với lần huấn luyện MLflow (Track 5 / Module 6)."""
from lib.clock import parse_utc, run_id
from lib.runevent import dataset, to_wire
from lib.types import DatasetRef, RunContext
from stretch.ol_facets import MLFLOW_SCHEMA, NAMESPACE, PRODUCER

TRAIN_JOB = "train_cancel_model"


def training_run_record(gate: dict, snapshot: dict, params: dict) -> dict:
    """Gate training on PUBLISH decision and build MLflow tags and dataset digest metadata."""
    decision = gate.get("decision")
    if decision != "PUBLISH":
        return {"allowed": False, "reason": f"GATE_{decision}", "tags": {}}

    sha = str(snapshot["sha256"])
    return {
        "allowed": True,
        "reason": None,
        "tags": {
            "lineage.dataset_name": str(snapshot["name"]),
            "lineage.dataset_version": str(snapshot["version"]),
            "lineage.dataset_sha256": sha,
            "lineage.gate_decision": str(decision),
            "lineage.candidate_id": str(gate["candidate_id"]),
        },
        "dataset": {
            "name": str(snapshot["name"]),
            "digest": sha[:16],
            "context": "training",
            "rows": snapshot["rows"],
        },
        "params": dict(params),
    }


def training_event(record: dict, mlflow_run_id: str, experiment: str, event_time: str) -> dict:
    """Emit a COMPLETE OpenLineage RunEvent for training with dataset version and mlflow facets."""
    if not record.get("allowed"):
        raise ValueError("Không thể phát sự kiện huấn luyện khi cổng không PUBLISH")

    tags = record["tags"]
    ds_info = record["dataset"]
    ds_version = tags["lineage.dataset_version"]
    ctx = RunContext(
        run_id=run_id(ds_version, TRAIN_JOB),
        job_name=TRAIN_JOB,
        event_time=parse_utc(event_time),
    )
    gold_input = dataset(DatasetRef(NAMESPACE, ds_info["name"], ds_version))
    ev = to_wire(ctx, "COMPLETE", [gold_input], [])
    ev["run"]["facets"]["mlflow"] = {
        "_producer": PRODUCER,
        "_schemaURL": MLFLOW_SCHEMA,
        "runId": mlflow_run_id,
        "experiment": experiment,
        "datasetDigest": ds_info["digest"],
    }
    return ev


def log_to_mlflow(record: dict, tracking_uri: str, experiment: str) -> str:
    """Log params, lineage tags, and dataset input to a local MLflow tracking backend."""
    if not record.get("allowed"):
        raise ValueError("Cổng chưa PUBLISH, từ chối ghi nhận run huấn luyện")

    import mlflow
    from mlflow.entities import Dataset as MlflowDataset, DatasetInput, InputTag
    from mlflow.tracking import MlflowClient

    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment)
    with mlflow.start_run() as run:
        mlflow.log_params(record["params"])
        mlflow.set_tags(record["tags"])
        ds_meta = record["dataset"]
        client = MlflowClient(tracking_uri=tracking_uri)
        ds_entity = MlflowDataset(
            name=ds_meta["name"],
            digest=ds_meta["digest"],
            source_type="gold_snapshot",
            source=record["tags"]["lineage.dataset_version"],
        )
        client.log_inputs(
            run.info.run_id,
            [DatasetInput(ds_entity, [InputTag("mlflow.data.context", ds_meta["context"])])],
        )
        return run.info.run_id
