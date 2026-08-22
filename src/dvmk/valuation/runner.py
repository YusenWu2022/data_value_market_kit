from copy import deepcopy
from pathlib import Path

from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_json
from dvmk.core.run_metadata import add_input_artifact, finish_run, start_run

from .registry import get_valuator, import_builtin_valuators
from .requirements import collect_requirements

VALUATION_SCHEMA_VERSION = "dvmk.valuation/v2"
SUPPORTED_EVALUATION_SCHEMAS = {None, "dvmk.evaluation/v1", "dvmk.evaluation/v2"}


def _merge_context(*contexts):
    merged = {}
    for context in contexts:
        for key, value in (context or {}).items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key] = _merge_context(merged[key], value)
            else:
                merged[key] = deepcopy(value)
    return merged


def _task_applies(user, task):
    user_id = str(user.get("user_id", "buyer"))
    task_id = str(task.get("task_id", "task"))
    assigned_user = task.get("user_id")
    assigned_users = task.get("user_ids")
    assigned_tasks = user.get("task_ids")
    if assigned_user is not None and str(assigned_user) != user_id:
        return False
    if isinstance(assigned_users, str):
        assigned_users = [assigned_users]
    if isinstance(assigned_tasks, str):
        assigned_tasks = [assigned_tasks]
    if assigned_users is not None and user_id not in {str(item) for item in assigned_users}:
        return False
    if assigned_tasks is not None and task_id not in {str(item) for item in assigned_tasks}:
        return False
    return True


def run_valuation(
    config_path: str,
    eval_vector_path: str,
    output_dir: str | None = None,
    requirement_paths: list[str] | None = None,
):
    import_builtin_valuators()
    config = load_yaml(config_path)["valuation"]
    out_dir = ensure_dir(output_dir or config.get("output_dir", "outputs/valuation"))
    seed = int(config.get("seed", 0))
    run_metadata = start_run("valuation", config_path, seed=seed)
    add_input_artifact(run_metadata, eval_vector_path, role="evaluation_vector")
    eval_payload = (
        load_yaml(eval_vector_path) if str(eval_vector_path).endswith((".yaml", ".yml")) else None
    )
    if eval_payload is None:
        import json

        with open(eval_vector_path, "r", encoding="utf-8") as f:
            eval_payload = json.load(f)
    input_schema = eval_payload.get("schema_version")
    if input_schema not in SUPPORTED_EVALUATION_SCHEMAS:
        raise ValueError(f"Unsupported evaluation artifact schema: {input_schema!r}")
    warnings = []
    if input_schema is None:
        warnings.append("Evaluation input has no schema_version; treated as a legacy artifact.")
    vector = eval_payload["metrics"]
    product_id = eval_payload.get("product_id", config.get("product_id", "product"))
    requirements = collect_requirements(config, config_path, requirement_paths)
    for source in requirements["metadata"].get("sources", []):
        if Path(source).is_file():
            add_input_artifact(run_metadata, source, role="requirements")

    valuator_cfg = config["value_function"]
    valuator_cls = get_valuator(valuator_cfg["name"])
    valuator = valuator_cls(**valuator_cfg.get("params", {}))
    fit_preferences = getattr(valuator, "fit_preferences", None)
    if fit_preferences is not None:
        fit_preferences(requirements["preferences"])

    users = requirements["users"]
    tasks = requirements["tasks"]
    if not users:
        inferred_users = sorted(
            {str(row["user_id"]) for row in requirements["preferences"] if row.get("user_id")}
        )
        users = [{"user_id": user_id} for user_id in inferred_users] or [{"user_id": "buyer"}]
    if not tasks:
        inferred_tasks = sorted(
            {str(row["task_id"]) for row in requirements["preferences"] if row.get("task_id")}
        )
        tasks = [{"task_id": task_id} for task_id in inferred_tasks] or [{"task_id": "task"}]

    results = []
    for user in users:
        for task in tasks:
            if not _task_applies(user, task):
                continue
            task_ctx = dict(task)
            task_ctx["product_id"] = product_id
            rights_bundle = _merge_context(
                requirements["rights_bundle"],
                user.get("rights_bundle"),
                task.get("rights_bundle"),
            )
            cost_context = _merge_context(
                requirements["cost_context"],
                user.get("cost_context"),
                task.get("cost_context"),
            )
            res = valuator.value(
                evaluation_vector=vector,
                user_context=user,
                task_context=task_ctx,
                rights_bundle=rights_bundle,
                cost_context=cost_context,
            )
            results.append(res.to_dict())

    payload = {
        "schema_version": VALUATION_SCHEMA_VERSION,
        "product_id": product_id,
        "values": results,
        "requirements": {
            "num_users": len(users),
            "num_tasks": len(tasks),
            "num_preferences": len(requirements["preferences"]),
            "num_valuations": len(results),
            "sources": requirements["metadata"].get("sources", []),
        },
    }
    model_report = getattr(valuator, "model_report", None)
    if model_report is not None:
        payload["formal_value_model"] = model_report()
    if eval_payload.get("distribution_id") is not None:
        payload["distribution_id"] = eval_payload["distribution_id"]
    if eval_payload.get("evaluation_name") is not None:
        payload["evaluation_name"] = eval_payload["evaluation_name"]
    payload["run_metadata"] = finish_run(run_metadata, warnings=warnings)
    write_json(out_dir / "value_results.json", payload)
    return payload
