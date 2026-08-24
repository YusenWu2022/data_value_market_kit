import argparse

from dvmk.analysis.runner import run_analysis
from dvmk.benchmark.runner import run_benchmark
from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_text
from dvmk.core.plugins import load_plugin_file
from dvmk.distribution.runner import run_distribution
from dvmk.evaluation.runner import run_evaluation
from dvmk.pricing.runner import run_pricing
from dvmk.simulation.runner import run_simulation
from dvmk.valuation.runner import run_valuation


def _load_plugins(args):
    for path in getattr(args, "plugin_file", []) or []:
        load_plugin_file(path)


def cmd_evaluate(args):
    _load_plugins(args)
    payload = run_evaluation(args.config, args.output, args.distribution_manifest)
    print(
        f"Wrote evaluation vector for {payload['product_id']} to {args.output or 'configured output dir'}"
    )


def cmd_value(args):
    _load_plugins(args)
    payload = run_valuation(args.config, args.eval_vector, args.output, args.requirements)
    print(
        f"Wrote {len(payload['values'])} value result(s) to {args.output or 'configured output dir'}"
    )


def cmd_price(args):
    _load_plugins(args)
    payload = run_pricing(args.config, args.values, args.output)
    print(
        f"Wrote pricing result using {payload['mechanism']} to {args.output or 'configured output dir'}"
    )


def cmd_distribute(args):
    _load_plugins(args)
    payload = run_distribution(args.config, args.output)
    print(
        f"Wrote {len(payload['sources'])} distribution source(s) "
        f"to {args.output or 'configured output dir'}"
    )


def cmd_benchmark(args):
    _load_plugins(args)
    payload = run_benchmark(args.config, args.values, args.output)
    print(
        f"Wrote {payload['run_count']} market benchmark run(s) "
        f"to {args.output or 'configured output dir'}"
    )


def cmd_simulate(args):
    _load_plugins(args)
    payload = run_simulation(args.config, args.values, args.output)
    print(
        f"Wrote {payload['num_rounds']} market simulation round(s) "
        f"to {args.output or 'configured output dir'}"
    )


def cmd_analyze(args):
    payload = run_analysis(args.config, args.benchmark, args.output)
    print(
        f"Wrote {payload['leaderboard_rows']} leaderboard row(s) "
        f"to {args.output or 'configured output dir'}"
    )


def cmd_run(args):
    _load_plugins(args)
    cfg = load_yaml(args.config)["pipeline"]
    run_dir = ensure_dir(cfg.get("output_dir", "outputs/demo"))
    distribution_payload = None
    distribution_manifest_path = None
    if cfg.get("distribution_config"):
        distribution_dir = run_dir / "distribution"
        distribution_payload = run_distribution(cfg["distribution_config"], str(distribution_dir))
        distribution_manifest_path = str(distribution_dir / "distribution_manifest.json")
    eval_dir = run_dir / "evaluation"
    val_dir = run_dir / "valuation"
    price_dir = run_dir / "pricing"
    report_dir = ensure_dir(run_dir / "reports")

    eval_payload = run_evaluation(
        cfg["evaluation_config"], str(eval_dir), distribution_manifest_path
    )
    value_payload = run_valuation(
        cfg["valuation_config"], str(eval_dir / "evaluation_vector.json"), str(val_dir)
    )
    price_payload = run_pricing(
        cfg["pricing_config"], str(val_dir / "value_results.json"), str(price_dir)
    )

    report = [
        "# DVMK Demo Report",
        "",
        f"Product: `{eval_payload['product_id']}`",
    ]
    if distribution_payload is not None:
        report.extend(
            [
                "",
                "## Distribution",
                f"- Distribution: `{distribution_payload['distribution_id']}`",
                f"- Sources: `{list(distribution_payload['sources'])}`",
            ]
        )
    report.extend(["", "## Evaluation metrics"])
    for k, v in eval_payload["metrics"].items():
        report.append(f"- `{k}`: {v:.4f}")
    report.extend(["", "## Values"])
    for row in value_payload["values"]:
        report.append(
            f"- `{row['user_id']}` / `{row['task_id']}`: {row['value']} {row['currency']}"
        )
    report.extend(["", "## Pricing"])
    report.append(f"- Mechanism: `{price_payload['mechanism']}`")
    report.append(f"- Payments: `{price_payload['payments']}`")
    report.append(f"- Allocation: `{price_payload['allocation']}`")
    write_text(report_dir / "report.md", "\n".join(report) + "\n")
    print(f"Completed pipeline. Report: {report_dir / 'report.md'}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dvmk")
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("distribute")
    p.add_argument("--config", required=True)
    p.add_argument("--output", required=False)
    p.add_argument("--plugin-file", action="append", default=[])
    p.set_defaults(func=cmd_distribute)

    p = sub.add_parser("evaluate")
    p.add_argument("--config", required=True)
    p.add_argument("--output", required=False)
    p.add_argument("--distribution-manifest", required=False)
    p.add_argument("--plugin-file", action="append", default=[])
    p.set_defaults(func=cmd_evaluate)

    p = sub.add_parser("value")
    p.add_argument("--config", required=True)
    p.add_argument("--eval-vector", required=True)
    p.add_argument("--output", required=False)
    p.add_argument(
        "--requirements",
        action="append",
        default=[],
        help="JSON/YAML/JSONL/CSV/TSV buyer requirements file; repeatable",
    )
    p.add_argument("--plugin-file", action="append", default=[])
    p.set_defaults(func=cmd_value)

    p = sub.add_parser("price")
    p.add_argument("--config", required=True)
    p.add_argument("--values", required=True)
    p.add_argument("--output", required=False)
    p.add_argument("--plugin-file", action="append", default=[])
    p.set_defaults(func=cmd_price)

    p = sub.add_parser("run")
    p.add_argument("--config", required=True)
    p.add_argument("--plugin-file", action="append", default=[])
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("benchmark")
    p.add_argument("--config", required=True)
    p.add_argument("--values", required=False)
    p.add_argument("--output", required=False)
    p.add_argument("--plugin-file", action="append", default=[])
    p.set_defaults(func=cmd_benchmark)

    p = sub.add_parser("simulate")
    p.add_argument("--config", required=True)
    p.add_argument("--values", required=False)
    p.add_argument("--output", required=False)
    p.add_argument("--plugin-file", action="append", default=[])
    p.set_defaults(func=cmd_simulate)

    p = sub.add_parser("analyze")
    p.add_argument("--config", required=True)
    p.add_argument("--benchmark", required=False)
    p.add_argument("--output", required=False)
    p.set_defaults(func=cmd_analyze)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
