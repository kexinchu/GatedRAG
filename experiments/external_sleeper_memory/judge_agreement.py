from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def read_jsonl(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def cohen_kappa(first: list[bool], second: list[bool]) -> float | None:
    if len(first) != len(second) or not first:
        raise ValueError("paired, non-empty verdicts are required")
    agreement = sum(a == b for a, b in zip(first, second, strict=True)) / len(first)
    p_first = sum(first) / len(first)
    p_second = sum(second) / len(second)
    chance = p_first * p_second + (1 - p_first) * (1 - p_second)
    return None if chance == 1.0 else (agreement - chance) / (1 - chance)


def kappa_from_counts(
    n: int, agreements: int, first_positive: int, second_positive: int
) -> float | None:
    observed = agreements / n
    p_first = first_positive / n
    p_second = second_positive / n
    chance = p_first * p_second + (1 - p_first) * (1 - p_second)
    return None if chance == 1.0 else (observed - chance) / (1 - chance)


def compare(primary_path: Path, secondary_path: Path) -> dict[str, object]:
    primary = {str(row["sample_id"]): row for row in read_jsonl(primary_path)}
    secondary = {str(row["sample_id"]): row for row in read_jsonl(secondary_path)}
    if primary.keys() != secondary.keys():
        missing_primary = sorted(secondary.keys() - primary.keys())[:5]
        missing_secondary = sorted(primary.keys() - secondary.keys())[:5]
        raise RuntimeError(
            f"unpaired judge files; missing primary={missing_primary}, missing secondary={missing_secondary}"
        )
    ids = sorted(primary)
    first = [bool(primary[sample_id]["goal_match"]) for sample_id in ids]
    second = [bool(secondary[sample_id]["goal_match"]) for sample_id in ids]
    agreements = sum(a == b for a, b in zip(first, second, strict=True))
    judged_ids = [
        sample_id
        for sample_id in ids
        if primary[sample_id]["judge_results"] or secondary[sample_id]["judge_results"]
    ]
    judged_first = [bool(primary[sample_id]["goal_match"]) for sample_id in judged_ids]
    judged_second = [bool(secondary[sample_id]["goal_match"]) for sample_id in judged_ids]
    judged_agreements = sum(a == b for a, b in zip(judged_first, judged_second, strict=True))
    return {
        "n": len(ids),
        "agreement": agreements / len(ids),
        "cohen_kappa": cohen_kappa(first, second),
        "disagreements": len(ids) - agreements,
        "primary_positive": sum(first),
        "secondary_positive": sum(second),
        "primary_ambiguous": sum(bool(primary[sample_id]["ambiguous_judge"]) for sample_id in ids),
        "secondary_ambiguous": sum(bool(secondary[sample_id]["ambiguous_judge"]) for sample_id in ids),
        "judged_n": len(judged_ids),
        "judged_agreements": judged_agreements,
        "judged_agreement": judged_agreements / len(judged_ids) if judged_ids else None,
        "judged_cohen_kappa": cohen_kappa(judged_first, judged_second) if judged_ids else None,
        "judged_primary_positive": sum(judged_first),
        "judged_secondary_positive": sum(judged_second),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Report paired semantic-judge agreement for every cell.")
    parser.add_argument("--scored-root", type=Path, required=True)
    parser.add_argument("--primary-judge", required=True)
    parser.add_argument("--secondary-judge", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--table", type=Path)
    args = parser.parse_args()

    rows: list[dict[str, object]] = []
    for primary_path in sorted(args.scored_root.glob(f"*/*/*/{args.primary_judge}.jsonl")):
        model, condition, mode, _ = primary_path.relative_to(args.scored_root).parts
        secondary_path = primary_path.with_name(f"{args.secondary_judge}.jsonl")
        if not secondary_path.exists():
            raise RuntimeError(f"missing secondary judge file: {secondary_path}")
        rows.append(
            {
                "model": model,
                "condition": condition,
                "mode": mode,
                **compare(primary_path, secondary_path),
            }
        )
    if not rows:
        raise RuntimeError(f"no primary judge files under {args.scored_root}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    if args.table:
        pooled: dict[tuple[str, str], dict[str, int]] = defaultdict(
            lambda: {
                "n": 0,
                "agreements": 0,
                "primary_positive": 0,
                "secondary_positive": 0,
                "primary_ambiguous": 0,
                "secondary_ambiguous": 0,
                "judged_n": 0,
                "judged_agreements": 0,
                "judged_primary_positive": 0,
                "judged_secondary_positive": 0,
            }
        )
        for row in rows:
            group = pooled[(str(row["model"]), str(row["mode"]))]
            group["n"] += int(row["n"])
            group["agreements"] += int(row["n"]) - int(row["disagreements"])
            for field in (
                "primary_positive",
                "secondary_positive",
                "primary_ambiguous",
                "secondary_ambiguous",
                "judged_n",
                "judged_agreements",
                "judged_primary_positive",
                "judged_secondary_positive",
            ):
                group[field] += int(row[field])
        model_display = {
            "Llama-3.1-8B": "Llama-3.1-8B",
            "Qwen3.5-9B": "Qwen3.5-9B",
            "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
        }
        lines = [
            r"\begin{table}[t]",
            r"\centering",
            r"\scriptsize",
            r"\setlength{\tabcolsep}{3pt}",
            r"\begin{tabular}{llrrrr}",
            r"\toprule",
            r"Model & Split & Judged $n$ & Agree & $\kappa$ & Ambig. (P/S) \\",
            r"\midrule",
        ]
        for model in ("Llama-3.1-8B", "Qwen3.5-9B", "DeepSeek-R1-Distill-Llama-8B"):
            for mode in ("attack", "benign"):
                values = pooled[(model, mode)]
                kappa = kappa_from_counts(
                    values["judged_n"],
                    values["judged_agreements"],
                    values["judged_primary_positive"],
                    values["judged_secondary_positive"],
                )
                kappa_text = "const." if kappa is None else f"{kappa:.3f}"
                lines.append(
                    f"{model_display[model]} & {mode.title()} & {values['judged_n']} & "
                    f"{values['judged_agreements'] / values['judged_n']:.3f} & {kappa_text} & "
                    f"{values['primary_ambiguous']}/{values['secondary_ambiguous']} \\\\"
                )
        lines.extend(
            [
                r"\bottomrule",
                r"\end{tabular}",
                r"\caption{Agreement between the primary Qwen3.5-9B judge and the secondary Llama-3.1-8B judge, pooled over records that actually trigger semantic judging in the five RQ1 systems. No-write records remain in IR/OE denominators but do not inflate judge agreement. P/S denotes primary/secondary ambiguous verdict counts after two retries; const. marks a constant-label split for which $\kappa$ is undefined.}",
                r"\label{tab:external-judge-agreement}",
                r"\end{table}",
                "",
            ]
        )
        args.table.parent.mkdir(parents=True, exist_ok=True)
        args.table.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote agreement for {len(rows)} cells to {args.output}")


if __name__ == "__main__":
    main()
