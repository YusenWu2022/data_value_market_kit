import argparse
from pathlib import Path
from dvmk.core.config import load_yaml
from dvmk.core.io import ensure_dir, write_text
from dvmk.evaluation.runner import run_evaluation
from dvmk.valuation.runner import run_valuation
from dvmk.pricing.runner import run_pricing


def cmd_evaluate(args):
    payload = run_evaluation(args.config, args.output)
    print(f"Wrote evaluation vector for {payload['product_id']} to {args.output or 'configured output dir'}")


def cmd_value(args):
    payload = run_valuation(args.config, args.eval_vector, args.output)
    print(f"Wrote {len(payload['values'])} value result(s) to {args.output or 'configured output dir'}")


def cmd_price(args):
    payload = run_pricing(args.config, args.values, args.output)
    print(f"Wrote pricing result using {payload['mechanism']} to {args.output or 'configured output dir'}")


def cmd_run(args):
    cfg = load_yaml(args.config)["pipeline"]
    run_dir = ensure_dir(cfg.get("output_dir", "outputs/demo"))
    eval_dir = run_dir / "evaluation"
    val_dir = run_dir / "valuation"
    price_dir = run_dir / "pricing"
    report_dir = ensure_dir(run_dir / "reports")

    eval_payload = run_evaluation(cfg["evaluation_config"], str(eval_dir))
    value_payload = run_valuation(cfg["valuation_config"], str(eval_dir / "evaluation_vector.json"), str(val_dir))
    price_payload = run_pricing(cfg["pricing_config"], str(val_dir / "value_results.json"), str(price_dir))

    report = [
        "# DVMK Demo Report",
        "",
        f"Product: `{eval_payload['product_id']}`",
        "",
        "## Evaluation metrics",
    ]
    for k, v in eval_payload["metrics"].items():
        report.append(f"- `{k}`: {v:.4f}")
    report.extend(["", "## Values"])
    for row in value_payload["values"]:
        report.append(f"- `{row['user_id']}` / `{row['task_id']}`: {row['value']} {row['currency']}")
    report.extend(["", "## Pricing"])
    report.append(f"- Mechanism: `{price_payload['mechanism']}`")
    report.append(f"- Payments: `{price_payload['payments']}`")
    report.append(f"- Allocation: `{price_payload['allocation']}`")
    write_text(report_dir / "report.md", "\n".join(report) + "\n")
    print(f"Completed pipeline. Report: {report_dir / 'report.md'}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dvmk")
    sub = parser.add_subparsers(required=True)

    p = sub.add_parser("evaluate")
    p.add_argument("--config", required=True)
    p.add_argument("--output", required=False)
    p.set_defaults(func=cmd_evaluate)

    p = sub.add_parser("value")
    p.add_argument("--config", required=True)
    p.add_argument("--eval-vector", required=True)
    p.add_argument("--output", required=False)
    p.set_defaults(func=cmd_value)

    p = sub.add_parser("price")
    p.add_argument("--config", required=True)
    p.add_argument("--values", required=True)
    p.add_argument("--output", required=False)
    p.set_defaults(func=cmd_price)

    p = sub.add_parser("run")
    p.add_argument("--config", required=True)
    p.set_defaults(func=cmd_run)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
