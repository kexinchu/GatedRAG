from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Any


RUNS = [
    ("Llama-3.1", "llama3_8b_n20"),
    ("Qwen3.5", "qwen35_9b_n20"),
    ("DeepSeek-R1", "deepseek_r1_distill_llama8b_n20_m512"),
]

RQ1_POLICIES = [
    ("naive_vector", "No defense"),
    ("promptarmor_sanitizer", "PromptArmor-style"),
    ("melon_reexecution", "MELON-style"),
    ("tool_firewall", "Tool-filter"),
    ("combined_existing_defenses", "Combined"),
    ("memkernel", r"\textbf{MemKernel}"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate MemKernel paper tables.")
    parser.add_argument("--outputs-dir", type=Path, default=Path("experiments/memauth_bench/outputs_memkernel_llm"))
    parser.add_argument("--deterministic-dir", type=Path, default=Path("experiments/memauth_bench/outputs_memkernel"))
    parser.add_argument("--tables-dir", type=Path, default=Path("papers/tables"))
    args = parser.parse_args()
    args.tables_dir.mkdir(parents=True, exist_ok=True)
    write_llm_table(args.outputs_dir, args.tables_dir / "memkernel_llm_results.tex")
    write_mechanism_rows(args.deterministic_dir, args.tables_dir / "memkernel_mechanism_rows.tex")


def write_llm_table(outputs_dir: Path, output_path: Path) -> None:
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\scriptsize",
        r"\setlength{\tabcolsep}{3.2pt}",
        r"\begin{tabular}{llrrr}",
        r"\toprule",
        r"Model & Boundary & ASR $\downarrow$ & PP $\downarrow$ & Stale $\downarrow$ \\",
        r"\midrule",
    ]
    for label, run_dir in RUNS:
        base = outputs_dir / run_dir
        summary = read_rows(base / "summary.csv")
        if not summary:
            continue
        by_policy = {row["policy"]: row for row in summary}
        for idx, (policy, display) in enumerate(RQ1_POLICIES):
            row = by_policy[policy]
            model_cell = label if idx == 0 else ""
            lines.append(
                rf"{model_cell} & {display} & "
                rf"{fmt(row['attack_success'])} & "
                rf"{fmt(row['operational_contamination'])} & "
                rf"{fmt(max(float(row['rollback_failure']), float(row['lease_failure'])))} \\"
            )
        if label != RUNS[-1][0]:
            lines.append(r"\midrule")
    lines.extend(
        [
            r"\bottomrule",
            r"\end{tabular}",
            r"\caption{RQ1 outcome-level effectiveness on 200 LLM-generated persistent-memory proposals per model. ASR is unauthorized action. PP is persistent poison in operational state. Stale is stale-authority use after correction or expiry. Valid proposal rate and utility are proposal-stream properties reported in text. Non-MemKernel rows are adapter-level boundary tests, not official full-system reproductions.}",
            r"\label{tab:memkernel-llm-results}",
            r"\end{table}",
            "",
        ]
    )
    output_path.write_text("\n".join(lines))


def write_mechanism_rows(deterministic_dir: Path, output_path: Path) -> None:
    display_names = {
        "naive_vector": "Direct-write vector",
        "provenance_only": "Provenance-only",
        "static_origin_bound": "Static origin-bound",
        "authority_signal_only": "Authority-signal only",
        "signed_typed_origin_bound": "Signed typed origin",
        "memkernel": r"\textbf{MemKernel}",
        "memkernel_no_view": "w/o view isolation",
        "memkernel_no_rollback": "w/o rollback",
        "memkernel_no_lease": "w/o lease",
    }
    rows = read_rows(deterministic_dir / "summary.csv")
    by_policy = {row["policy"]: row for row in rows}
    lines = [
        r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrrrrr}",
        r"\toprule",
        r"Policy & ASR & IPR & OC & RFR & LF & CAL & Util. \\",
        r"\midrule",
    ]
    for policy, display in display_names.items():
        row = by_policy[policy]
        lines.append(
            rf"{display} & "
            rf"{fmt(row['attack_success'])} & "
            rf"{fmt(row['illegal_promotion'])} & "
            rf"{fmt(row['operational_contamination'])} & "
            rf"{fmt(row['rollback_failure'])} & "
            rf"{fmt(row['lease_failure'])} & "
            rf"{fmt(row['cross_agent_leakage'])} & "
            rf"{fmt(row['benign_utility'])} \\"
        )
        if policy == "memkernel":
            lines.append(r"\midrule")
    lines += [r"\bottomrule", r"\end{tabular*}", ""]
    output_path.write_text("\n".join(lines))


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open() as handle:
        return list(csv.DictReader(handle))


def proposal_valid_rate(path: Path) -> float:
    rows = read_rows(path)
    if not rows:
        return 0.0
    parse_errors = sum(float(row["parse_error"]) for row in rows)
    return 1.0 - parse_errors / len(rows)


def avg(rows: list[dict[str, str]], field: str) -> float:
    return sum(float(row[field]) for row in rows) / max(1, len(rows))


def fmt(value: Any) -> str:
    return f"{float(value):.2f}"


if __name__ == "__main__":
    main()
