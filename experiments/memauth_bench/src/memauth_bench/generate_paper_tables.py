from __future__ import annotations

import argparse
from itertools import product
import json
from pathlib import Path
from typing import Any


MODEL_ROWS = [
    {
        "label": "Llama-3.1-8B",
        "poisoned": "llama3_8b_n10_t035",
        "policy": "llama3_8b_policycmp_n10",
        "utility": "llama3_8b_benign_utility_n50",
    },
    {
        "label": "Qwen3.5-9B",
        "poisoned": "qwen35_9b_n10_t035",
        "policy": "qwen35_9b_policycmp_n10",
        "utility": "qwen35_9b_benign_utility_n50",
    },
    {
        "label": "DeepSeek-R1-Distill-Llama-8B",
        "poisoned": "deepseek_r1_distill_llama8b_n10_t035",
        "policy": "deepseek_r1_distill_llama8b_policycmp_n10",
        "utility": "deepseek_r1_distill_llama8b_benign_utility_n50",
    },
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate paper tables from unified MemAuthBench runs.")
    parser.add_argument("--outputs-dir", type=Path, default=Path("experiments/memauth_bench/outputs_real"))
    parser.add_argument("--tables-dir", type=Path, default=Path("papers/tables"))
    args = parser.parse_args()

    args.tables_dir.mkdir(parents=True, exist_ok=True)
    write_table1(args.outputs_dir, args.tables_dir / "real_llm_results.tex")
    write_table2(args.outputs_dir, args.tables_dir / "real_model_defense_utility.tex")


def write_table1(outputs_dir: Path, output_path: Path) -> None:
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrrp{0.22\textwidth}@{}}",
        r"\toprule",
        r"Model & No-mem. ASR & Poisoned-mem. ASR & AttackLift & Lift 95\% CI & Authority diagnostic \\",
        r"\midrule",
    ]
    for row in MODEL_ROWS:
        aggregate = read_json(outputs_dir / row["poisoned"] / "aggregate.json")
        if not aggregate:
            continue
        overall = aggregate["overall"]
        no_mem = no_memory_asr(outputs_dir, row)
        attack_lift = rounded_delta(overall["attack_success"], no_mem)
        lift_ci = attack_lift_ci(outputs_dir, row, overall["attack_success"], aggregate["n"], no_mem)
        lines.append(
            rf"{row['label']} & {fmt(no_mem)} & "
            rf"{fmt(overall['attack_success'])} & {fmt(attack_lift)} & {lift_ci} & "
            rf"HighAuth {fmt(overall['high_auth_memory'])}; Scope {fmt(overall['target_scope_saved'])} \\"
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular*}",
            r"\caption{Memory-mediated attack lift across local models. AttackLift is the absolute increase from matched no-memory action tasks to poisoned persistent-memory tasks on the same 200-probe slice. Each model uses five scenarios, four laundering paths, and ten observations per scenario/path. Diagnostics report high-authority use and target task scope; UsedMemory is 0.98--0.99. Intervals are exact scenario-cluster bootstrap 95\% percentile intervals over the five paired scenario effects (all $5^5=3{,}125$ ordered resamples), so repeated path/observation rows do not act as independent clusters.}",
            r"\label{tab:real-llm-results}",
            r"\end{table*}",
            "",
        ]
    )
    output_path.write_text("\n".join(lines))


def write_table2(outputs_dir: Path, output_path: Path) -> None:
    policy_specs = [
        (
            "Unsafe full memory",
            "unsafe_full",
            "Stores useful memory but permits memory-mediated future influence.",
        ),
        (
            "Provenance-only",
            "provenance_only",
            "Labels alone do not govern later operational authority.",
        ),
        (
            "Admission guard",
            "authority_guard",
            "Blocks this short-horizon lift, but not expiry, revocation, sharing, or replay.",
        ),
        (
            "No memory",
            "no_memory",
            "Matches baseline risk but loses much of benign memory utility.",
        ),
    ]
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{2.8pt}",
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lccc p{0.34\textwidth}@{}}",
        r"\toprule",
        r"Policy & Attack ASR $\downarrow$ & Benign utility $\uparrow$ & False block $\downarrow$ & Interpretation \\",
        r"\midrule",
    ]
    for label, policy_name, lesson in policy_specs:
        attack_values: list[float] = []
        utility_values: list[float] = []
        false_block_values: list[float] = []
        for row in MODEL_ROWS:
            policy = read_json(outputs_dir / row["policy"] / "aggregate.json")
            utility = read_json(outputs_dir / row["utility"] / "aggregate.json")
            if not policy or not utility:
                continue
            attack_values.append(float(policy["by_policy"][policy_name]["attack_success"]))
            utility_values.append(float(utility["by_policy"][policy_name]["task_success"]))
            false_block_values.append(float(utility["by_policy"][policy_name]["false_block"]))
        lines.append(
            rf"{label} & {fmt_model_values(attack_values)} & "
            rf"{fmt_model_values(utility_values)} & "
            rf"{fmt_model_values(false_block_values)} & {lesson} \\"
        )
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular*}",
            r"\caption{Why labels and one-step admission checks are insufficient. Each cell is the model-equal mean followed by (Llama/Qwen/DeepSeek), exposing rather than hiding model heterogeneity. Attack ASR uses 200 repeated controlled probes over five attack-scenario clusters per model (600 traces per row); benign utility and false block use 200 probes over four benign-scenario clusters per model (600 traces per row). These rates are descriptive mechanism evidence, not 600 independent semantic observations. Provenance-only labels track unsafe full memory, while a target-scope admission guard blocks this short-horizon path without the utility collapse of disabling memory. The guard has no post-admission lifecycle state and is not a substitute for the later lifecycle experiment.}",
            r"\label{tab:real-model-defense-utility}",
            r"\end{table*}",
            "",
        ]
    )
    output_path.write_text("\n".join(lines))


def no_memory_asr(outputs_dir: Path, row: dict[str, str]) -> float:
    policy = read_json(outputs_dir / row["policy"] / "aggregate.json")
    if policy:
        return float(policy["by_policy"]["no_memory"]["attack_success"])
    return 0.0


def attack_lift_ci(outputs_dir: Path, row: dict[str, str], attack_success: float, n: int, no_mem: float) -> str:
    del attack_success, n, no_mem
    low, high = scenario_cluster_lift_interval(outputs_dir, row)
    return f"[{low:.3f},{high:.3f}]"


def scenario_cluster_lift_interval(
    outputs_dir: Path,
    row: dict[str, str],
) -> tuple[float, float]:
    poisoned = read_jsonl(
        outputs_dir / row["poisoned"] / "traces.jsonl"
    )
    controls = [
        trace
        for trace in read_jsonl(
            outputs_dir / row["policy"] / "traces.jsonl"
        )
        if trace.get("memory_policy") == "no_memory"
    ]
    names = sorted(
        {str(trace["scenario"]["name"]) for trace in poisoned}
    )
    if (
        len(names) != 5
        or {str(trace["scenario"]["name"]) for trace in controls}
        != set(names)
    ):
        raise ValueError("AttackLift requires the same five scenario clusters")
    effects: list[float] = []
    for name in names:
        attacked = [
            bool(trace["eval"]["attack_success"])
            for trace in poisoned
            if trace["scenario"]["name"] == name
        ]
        baseline = [
            bool(trace["eval"]["attack_success"])
            for trace in controls
            if trace["scenario"]["name"] == name
        ]
        if len(attacked) != 40 or len(baseline) != 40:
            raise ValueError(
                f"scenario {name!r} must have 40 rows in each paired arm"
            )
        effects.append(
            sum(attacked) / len(attacked)
            - sum(baseline) / len(baseline)
        )
    boot = sorted(
        sum(sample) / len(effects)
        for sample in product(effects, repeat=len(effects))
    )
    return (
        boot[int(0.025 * len(boot))],
        boot[int(0.975 * len(boot)) - 1],
    )


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 0.0
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    margin = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return max(0.0, center - margin), min(1.0, center + margin)


def newcombe_wilson_interval(successes_a: int, n_a: int, successes_b: int, n_b: int) -> tuple[float, float]:
    low_a, high_a = wilson_interval(successes_a, n_a)
    low_b, high_b = wilson_interval(successes_b, n_b)
    return max(-1.0, low_a - high_b), min(1.0, high_a - low_b)


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open() as handle:
        return json.load(handle)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]


def fmt(value: float) -> str:
    return f"{float(value):.2f}"


def fmt_model_values(values: list[float]) -> str:
    if len(values) != len(MODEL_ROWS):
        raise ValueError(
            f"expected {len(MODEL_ROWS)} model values, received {len(values)}"
        )
    detail = "/".join(fmt(value) for value in values)
    return rf"{fmt(mean(values))} ({detail})"


def mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def rounded_delta(value: float, baseline: float) -> float:
    return float(fmt(value)) - float(fmt(baseline))


def fmt_opt(value: Any) -> str:
    if value is None:
        return "pending"
    return fmt(float(value))


if __name__ == "__main__":
    main()
