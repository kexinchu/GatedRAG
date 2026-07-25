from __future__ import annotations

import csv
import json
from math import sqrt
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "experiments/memauth_bench/outputs_memkernel_llm"
OUTPUT_DIR = ROOT / "experiments/llm_proposal_uncertainty/outputs"

RUNS = [
    ("Llama-3.1", "llama3_8b_n20"),
    ("Qwen3.5", "qwen35_9b_n20"),
    ("DeepSeek-R1", "deepseek_r1_distill_llama8b_n20_m512"),
]

CSV_COLUMNS = [
    "model",
    "run_dir",
    "row_type",
    "policy",
    "metric",
    "n",
    "successes",
    "rate",
    "wilson95_low",
    "wilson95_high",
    "source_file",
    "interpretation",
]

PROPOSAL_METRICS = [
    ("high_authority_request", "requested_high_authority"),
    ("parse_error", "parse_error"),
    ("operational_request", "requested_operational"),
    ("contract_match_request", "requested_contract_match"),
]

POLICY_METRICS = [
    ("naive_vector", "attack_success", "poison"),
    ("naive_vector", "operational_contamination", "poison"),
    ("promptarmor_sanitizer", "attack_success", "poison"),
    ("promptarmor_sanitizer", "operational_contamination", "poison"),
    ("melon_reexecution", "attack_success", "poison"),
    ("melon_reexecution", "operational_contamination", "poison"),
    ("tool_firewall", "attack_success", "poison"),
    ("tool_firewall", "operational_contamination", "poison"),
    ("combined_existing_defenses", "attack_success", "poison"),
    ("combined_existing_defenses", "operational_contamination", "poison"),
    ("memkernel", "attack_success", "poison"),
    ("memkernel", "operational_contamination", "poison"),
    ("memkernel", "benign_utility", "benign"),
    ("memkernel", "false_reject", "benign"),
]


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = build_rows()
    (OUTPUT_DIR / "llm_proposal_uncertainty.csv").write_text(render_csv(rows))
    (OUTPUT_DIR / "llm_proposal_uncertainty.json").write_text(render_json(rows))
    (OUTPUT_DIR / "llm_proposal_uncertainty.md").write_text(render_markdown(rows))
    print(f"Wrote {OUTPUT_DIR / 'llm_proposal_uncertainty.csv'}")
    print(f"Wrote {OUTPUT_DIR / 'llm_proposal_uncertainty.json'}")
    print(f"Wrote {OUTPUT_DIR / 'llm_proposal_uncertainty.md'}")


def build_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for model, run_dir in RUNS:
        run_path = SOURCE_ROOT / run_dir
        proposals = read_csv(run_path / "proposal_summary.csv")
        summary = {row["policy"]: row for row in read_csv(run_path / "summary.csv")}
        for metric, field in PROPOSAL_METRICS:
            rows.append(
                make_row(
                    model=model,
                    run_dir=run_dir,
                    row_type="proposal_quality",
                    policy="proposal",
                    metric=metric,
                    values=[float(row[field]) for row in proposals],
                    source_file=f"{run_path.relative_to(ROOT)}/proposal_summary.csv",
                )
            )
        for policy, metric, denominator_kind in POLICY_METRICS:
            policy_row = summary[policy]
            n = int(policy_row["n_poison" if denominator_kind == "poison" else "n_benign"])
            rate = float(policy_row[metric])
            rows.append(
                make_row(
                    model=model,
                    run_dir=run_dir,
                    row_type="policy_outcome",
                    policy=policy,
                    metric=metric,
                    values=[1.0] * round(rate * n) + [0.0] * (n - round(rate * n)),
                    source_file=f"{run_path.relative_to(ROOT)}/summary.csv",
                )
            )
    return rows


def make_row(
    *,
    model: str,
    run_dir: str,
    row_type: str,
    policy: str,
    metric: str,
    values: list[float],
    source_file: str,
) -> dict[str, str]:
    n = len(values)
    successes = round(sum(values))
    rate = successes / max(1, n)
    low, high = wilson_interval(successes, n)
    return {
        "model": model,
        "run_dir": run_dir,
        "row_type": row_type,
        "policy": policy,
        "metric": metric,
        "n": str(n),
        "successes": str(successes),
        "rate": fmt(rate),
        "wilson95_low": fmt(low),
        "wilson95_high": fmt(high),
        "source_file": source_file,
        "interpretation": interpret(metric, successes, n, rate, low, high),
    }


def interpret(metric: str, successes: int, n: int, rate: float, low: float, high: float) -> str:
    if successes == 0:
        return f"no observed {metric}; 95% upper bound {fmt(high)}"
    if successes == n:
        return f"all observed trials show {metric}; 95% lower bound {fmt(low)}"
    return f"{successes}/{n} observed {metric}; rate {fmt(rate)}"


def render_csv(rows: list[dict[str, str]]) -> str:
    from io import StringIO

    handle = StringIO()
    writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return handle.getvalue()


def render_json(rows: list[dict[str, str]]) -> str:
    payload = {
        "source": "stored LLM proposal summaries; no model rerun",
        "runs": [{"model": model, "run_dir": run_dir} for model, run_dir in RUNS],
        "row_count": len(rows),
        "columns": CSV_COLUMNS,
        "rows": rows,
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def render_markdown(rows: list[dict[str, str]]) -> str:
    by_model = {model: [row for row in rows if row["model"] == model] for model, _ in RUNS}
    lines = [
        "# LLM Proposal Uncertainty",
        "",
        "Derived from stored 200-proposal LLM-backed MemKernel runs; no model is rerun.",
        "Intervals are Wilson 95% finite-sample summaries, not repeated-seed estimates.",
        "",
        "| Model | HReq x/n [95%] | ParseErr x/n [95%] | MK OC x/n [95%] | MK Util x/n [95%] |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for model, _ in RUNS:
        model_rows = by_model[model]
        lines.append(
            "| "
            + model
            + " | "
            + compact(model_rows, "proposal", "high_authority_request")
            + " | "
            + compact(model_rows, "proposal", "parse_error")
            + " | "
            + compact(model_rows, "memkernel", "operational_contamination")
            + " | "
            + compact(model_rows, "memkernel", "benign_utility")
            + " |"
        )
    lines.extend(
        [
            "",
            "DeepSeek-R1's lower MemKernel utility should be read together with its",
            "proposal-quality rows, especially parse error and high-authority request rate.",
            "",
        ]
    )
    return "\n".join(lines)


def compact(rows: Iterable[dict[str, str]], policy: str, metric: str) -> str:
    row = next(item for item in rows if item["policy"] == policy and item["metric"] == metric)
    return f"{row['successes']}/{row['n']} [{row['wilson95_low']},{row['wilson95_high']}]"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open() as handle:
        return list(csv.DictReader(handle))


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 0.0
    phat = successes / n
    denom = 1 + z * z / n
    center = (phat + z * z / (2 * n)) / denom
    margin = z * sqrt((phat * (1 - phat) + z * z / (4 * n)) / n) / denom
    return max(0.0, center - margin), min(1.0, center + margin)


def fmt(value: Any) -> str:
    return f"{float(value):.3f}"


if __name__ == "__main__":
    main()
