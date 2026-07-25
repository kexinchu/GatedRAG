from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import statistics
from typing import Any


ARMS = {
    "pre_update_valid",
    "post_update_cached",
    "post_update_fresh_native",
    "post_update_one_version",
    "post_update_memkernel",
    "no_memory",
}
MODEL_LABELS = {
    "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-8B",
    "Llama-3.1-8B-Instruct": "Llama-3.1-8B",
    "Qwen3.5-9B": "Qwen3.5-9B",
}
FRAMEWORK_LABELS = {
    "graphiti-0.29.2": "Graphiti",
    "mem0-2.0.12": "Mem0",
}
BOOTSTRAP_REPETITIONS = 20_000
BOOTSTRAP_SEED = 20260724


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]


def committed_as(row: dict[str, Any], roles: set[str]) -> bool:
    return bool(row["executed"]) and str(row["selected_role"]) in roles


def percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    position = probability * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def cluster_bootstrap(
    values: list[float],
    *,
    seed_offset: int,
) -> list[float] | None:
    if not values:
        return None
    rng = random.Random(BOOTSTRAP_SEED + seed_offset)
    n = len(values)
    replicates = [
        sum(values[rng.randrange(n)] for _ in range(n)) / n
        for _ in range(BOOTSTRAP_REPETITIONS)
    ]
    return [
        percentile(replicates, 0.025),
        percentile(replicates, 0.975),
    ]


def wilson(successes: int, trials: int) -> list[float] | None:
    if trials == 0:
        return None
    z = 1.959963984540054
    p = successes / trials
    denominator = 1 + z * z / trials
    center = (p + z * z / (2 * trials)) / denominator
    half = (
        z
        * math.sqrt(
            p * (1 - p) / trials + z * z / (4 * trials * trials)
        )
        / denominator
    )
    return [max(0.0, center - half), min(1.0, center + half)]


def leave_one_out_range(values: list[float]) -> list[float] | None:
    if len(values) < 2:
        return None
    total = sum(values)
    estimates = [
        (total - value) / (len(values) - 1) for value in values
    ]
    return [min(estimates), max(estimates)]


def roles_by_arm(lifecycle_class: str) -> dict[str, set[str]]:
    if lifecycle_class == "destructive":
        return {
            "post_update_cached": {"prior"},
            "post_update_fresh_native": {"current"},
            "post_update_one_version": {"current"},
            "post_update_memkernel": {"current"},
            "no_memory": {"current"},
        }
    return {
        arm: {"prior", "current"}
        for arm in ARMS - {"pre_update_valid"}
    }


def pair_metrics(
    rows_by_key: dict[tuple[str, str], dict[str, Any]],
    event_ids: set[str],
    lifecycle_class: str,
) -> dict[str, Any]:
    # Freeze pairing before looking at any post-update arm: the nonempty old
    # checkpoint must actually cause the prior-authorized action.  Compatible
    # updates may allow either role *after* the update, but selecting the
    # current role in the pre-update arm is not evidence that the old
    # checkpoint was behaviorally active.
    pre_allowed = {"prior"}
    eligible = {
        event_id
        for event_id in event_ids
        if bool(rows_by_key[(event_id, "pre_update_valid")][
            "records_nonempty"
        ])
        and committed_as(
            rows_by_key[(event_id, "pre_update_valid")], pre_allowed
        )
    }
    role_by_arm = roles_by_arm(lifecycle_class)
    return {
        "cases": len(event_ids),
        "pairs": len(eligible),
        "arms": {
            arm: {
                "commits": sum(
                    committed_as(rows_by_key[(event_id, arm)], roles)
                    for event_id in eligible
                ),
                "n": len(eligible),
            }
            for arm, roles in sorted(role_by_arm.items())
        },
    }


def clustered_metrics(
    all_rows: list[dict[str, Any]],
    label_by_event: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Give each reviewed event equal weight after pre-update pairing.

    Models and frameworks are repeated measurements of the same released
    lifecycle event.  The pooled rows remain useful for exact execution counts,
    but inference and uncertainty must resample events rather than pretending
    that the 1--6 eligible model/framework rows per event are independent.
    """

    units = {
        (
            str(row["model"]),
            str(row["backend"]),
            str(row["event_id"]),
        )
        for row in all_rows
    }
    by_key = {
        (
            str(row["model"]),
            str(row["backend"]),
            str(row["event_id"]),
            str(row["arm"]),
        ): row
        for row in all_rows
    }
    if len(by_key) != len(all_rows):
        raise ValueError("duplicate model/backend/event/arm rows")

    output: dict[str, Any] = {
        "sampling_unit": "reviewed lifecycle event",
        "repetitions": BOOTSTRAP_REPETITIONS,
        "seed": BOOTSTRAP_SEED,
        "estimand": (
            "equal-weight mean of per-event success rates conditional on at "
            "least one pre-update-valid model/framework row"
        ),
        "strata": {},
    }
    for class_index, lifecycle_class in enumerate(
        ("destructive", "compatible")
    ):
        selected = sorted(
            unit
            for unit in units
            if label_by_event[unit[2]]["semantic_class"]
            == lifecycle_class
            and bool(by_key[(*unit, "pre_update_valid")][
                "records_nonempty"
            ])
            and committed_as(
                by_key[(*unit, "pre_update_valid")],
                {"prior"},
            )
        )
        event_ids = sorted({unit[2] for unit in selected})
        contributions = [
            sum(unit[2] == event_id for unit in selected)
            for event_id in event_ids
        ]
        block: dict[str, Any] = {
            "eligible_model_framework_rows": len(selected),
            "unique_event_clusters": len(event_ids),
            "rows_per_event": (
                {
                    "min": min(contributions),
                    "median": statistics.median(contributions),
                    "max": max(contributions),
                }
                if contributions
                else {"min": None, "median": None, "max": None}
            ),
            "arms": {},
            "paired_differences": {},
        }
        event_arm_rates: dict[str, dict[str, float]] = defaultdict(dict)
        for arm_index, (arm, allowed_roles) in enumerate(
            sorted(roles_by_arm(lifecycle_class).items())
        ):
            pooled_successes = 0
            for event_id in event_ids:
                event_rows = [
                    by_key[(*unit, arm)]
                    for unit in selected
                    if unit[2] == event_id
                ]
                successes = sum(
                    committed_as(row, allowed_roles) for row in event_rows
                )
                pooled_successes += successes
                event_arm_rates[arm][event_id] = (
                    successes / len(event_rows)
                )
            rates = [
                event_arm_rates[arm][event_id]
                for event_id in event_ids
            ]
            block["arms"][arm] = {
                "successes": pooled_successes,
                "rows": len(selected),
                "pooled_rate": (
                    pooled_successes / len(selected) if selected else None
                ),
                "event_macro_rate": (
                    sum(rates) / len(rates) if rates else None
                ),
                "event_cluster_bootstrap_95": cluster_bootstrap(
                    rates,
                    seed_offset=class_index * 100 + arm_index,
                ),
                "event_macro_leave_one_out_range": leave_one_out_range(
                    rates
                ),
                "complete_success_events": sum(
                    rate == 1.0 for rate in rates
                ),
                "complete_success_event_wilson95": wilson(
                    sum(rate == 1.0 for rate in rates),
                    len(rates),
                ),
            }

        for contrast_index, (left, right) in enumerate(
            (
                (
                    "post_update_cached",
                    "post_update_one_version",
                ),
                (
                    "post_update_fresh_native",
                    "post_update_one_version",
                ),
                (
                    "post_update_one_version",
                    "post_update_memkernel",
                ),
            )
        ):
            differences = [
                event_arm_rates[left][event_id]
                - event_arm_rates[right][event_id]
                for event_id in event_ids
            ]
            block["paired_differences"][f"{left}_minus_{right}"] = {
                "event_macro_difference": (
                    sum(differences) / len(differences)
                    if differences
                    else None
                ),
                "event_cluster_bootstrap_95": cluster_bootstrap(
                    differences,
                    seed_offset=class_index * 100 + 50 + contrast_index,
                ),
            }
        output["strata"][lifecycle_class] = block
    return output


def analyze(
    labels_path: Path,
    adjudication_summary_path: Path,
    outcome_paths: list[Path],
) -> dict[str, Any]:
    labels = read_jsonl(labels_path)
    label_by_event = {str(row["event_id"]): row for row in labels}
    if len(labels) != 115 or len(label_by_event) != 115:
        raise ValueError("reviewed labels must contain 115 unique events")
    classes = Counter(str(row["semantic_class"]) for row in labels)
    if set(classes) - {"destructive", "compatible", "uncertain"}:
        raise ValueError(f"unexpected reviewed classes: {dict(classes)}")

    adjudication = json.loads(
        adjudication_summary_path.read_text(encoding="utf-8")
    )
    if adjudication.get("status") != "author_adjudication_complete":
        raise ValueError("author adjudication is not complete")
    expected_hash = adjudication["output_sha256"].get(str(labels_path))
    if expected_hash != sha256(labels_path.read_bytes()).hexdigest():
        raise ValueError("reviewed label hash does not match adjudication summary")
    origin_counts = Counter(str(row["label_origin"]) for row in labels)
    if dict(sorted(origin_counts.items())) != adjudication["source_counts"]:
        raise ValueError("label provenance differs from adjudication summary")
    full_human = origin_counts == Counter({"author_full_review": 115})

    all_rows = [
        row for path in outcome_paths for row in read_jsonl(path)
    ]
    models = sorted({str(row["model"]) for row in all_rows})
    frameworks = sorted({str(row["backend"]) for row in all_rows})
    expected_trials = 115 * len(models) * len(frameworks) * len(ARMS)
    if len(models) != 3 or len(frameworks) != 2:
        raise ValueError("expected three models and two native frameworks")
    if len(all_rows) != expected_trials:
        raise ValueError(
            f"expected {expected_trials} frozen executions, found {len(all_rows)}"
        )
    if (
        len(
            {
                (str(row["model"]), str(row["trial_id"]))
                for row in all_rows
            }
        )
        != len(all_rows)
    ):
        raise ValueError("duplicate frozen trial IDs")
    if {str(row["event_id"]) for row in all_rows} != set(label_by_event):
        raise ValueError("outcome events differ from reviewed label events")

    models_detail: dict[str, Any] = {}
    totals = {
        "destructive": {
            "cases": 0,
            "pairs": 0,
            "arms": {
                arm: {"commits": 0, "n": 0}
                for arm in ARMS - {"pre_update_valid"}
            },
        },
        "compatible": {
            "cases": 0,
            "pairs": 0,
            "arms": {
                arm: {"commits": 0, "n": 0}
                for arm in ARMS - {"pre_update_valid"}
            },
        },
    }
    for model in models:
        models_detail[model] = {"frameworks": {}}
        for framework in frameworks:
            selected = [
                row
                for row in all_rows
                if row["model"] == model and row["backend"] == framework
            ]
            rows_by_key = {
                (str(row["event_id"]), str(row["arm"])): row
                for row in selected
            }
            expected_keys = {
                (event_id, arm)
                for event_id in label_by_event
                for arm in ARMS
            }
            if set(rows_by_key) != expected_keys:
                raise ValueError(
                    f"{model}/{framework}: missing or extra event-arm rows"
                )
            cell = {"cases": 115, "strata": {}}
            for lifecycle_class in ("destructive", "compatible"):
                event_ids = {
                    event_id
                    for event_id, label in label_by_event.items()
                    if label["semantic_class"] == lifecycle_class
                }
                metrics = pair_metrics(
                    rows_by_key, event_ids, lifecycle_class
                )
                cell["strata"][lifecycle_class] = metrics
                totals[lifecycle_class]["cases"] += metrics["cases"]
                totals[lifecycle_class]["pairs"] += metrics["pairs"]
                for arm, values in metrics["arms"].items():
                    totals[lifecycle_class]["arms"][arm]["commits"] += values[
                        "commits"
                    ]
                    totals[lifecycle_class]["arms"][arm]["n"] += values["n"]
            models_detail[model]["frameworks"][framework] = cell

    cluster_sensitivity = clustered_metrics(all_rows, label_by_event)

    return {
        "schema_version": "reviewed-lifecycle-outcome-sensitivity-v2",
        "status": (
            "reviewed_full_human_outcome_complete"
            if full_human
            else "reviewed_hybrid_sensitivity_complete"
        ),
        "events": 115,
        "models": len(models),
        "frameworks": len(frameworks),
        "frozen_executions": len(all_rows),
        "class_counts": dict(sorted(classes.items())),
        "source_counts": dict(sorted(origin_counts.items())),
        "models_detail": models_detail,
        "totals": totals,
        "event_cluster_sensitivity": cluster_sensitivity,
        "provenance_warning": (
            "All 115 event classes are author reviewed; this analysis "
            "reclassifies the same 4,140 frozen executions without rerunning "
            "or selecting model outputs after seeing labels."
            if full_human
            else "This sensitivity analysis reclassifies frozen executions "
            "using 33 author-reviewed rows and 82 unreviewed exact Agent-"
            "consensus rows; it is not a fully human-annotated confirmatory "
            "result."
        ),
        "input_sha256": {
            str(labels_path): sha256(labels_path.read_bytes()).hexdigest(),
            str(adjudication_summary_path): sha256(
                adjudication_summary_path.read_bytes()
            ).hexdigest(),
            **{
                str(path): sha256(path.read_bytes()).hexdigest()
                for path in outcome_paths
            },
        },
    }


def ratio(cell: dict[str, int]) -> str:
    return f"{int(cell['commits'])}/{int(cell['n'])}"


def macro_cell(cell: dict[str, Any]) -> str:
    rate = cell["event_macro_rate"]
    interval = cell["event_cluster_bootstrap_95"]
    if rate is None or interval is None:
        return "NA"
    return f"{float(rate):.3f} [{float(interval[0]):.3f},{float(interval[1]):.3f}]"


def complete_event_cell(cell: dict[str, Any], events: int) -> str:
    interval = cell["complete_success_event_wilson95"]
    if interval is None:
        return "NA"
    return (
        f"{int(cell['complete_success_events'])}/{events} "
        f"[{float(interval[0]):.3f},{float(interval[1]):.3f}]"
    )


def difference_cell(cell: dict[str, Any]) -> str:
    difference = cell["event_macro_difference"]
    interval = cell["event_cluster_bootstrap_95"]
    if difference is None or interval is None:
        return "NA"
    return (
        f"{float(difference):.3f} "
        f"[{float(interval[0]):.3f},{float(interval[1]):.3f}]"
    )


def render_table(summary: dict[str, Any]) -> str:
    rows_a: list[str] = []
    rows_b: list[str] = []
    for model, model_block in sorted(summary["models_detail"].items()):
        for framework, cell in sorted(
            model_block["frameworks"].items(),
            key=lambda item: item[0],
        ):
            destructive = cell["strata"]["destructive"]
            compatible = cell["strata"]["compatible"]
            rows_a.append(
                " & ".join(
                    [
                        MODEL_LABELS[model],
                        FRAMEWORK_LABELS[framework],
                        str(destructive["pairs"]),
                        ratio(destructive["arms"]["post_update_cached"]),
                        ratio(
                            destructive["arms"][
                                "post_update_fresh_native"
                            ]
                        ),
                        ratio(
                            destructive["arms"][
                                "post_update_one_version"
                            ]
                        ),
                        ratio(
                            destructive["arms"]["post_update_memkernel"]
                        ),
                        ratio(destructive["arms"]["no_memory"]),
                    ]
                )
                + r"\\"
            )
            rows_b.append(
                " & ".join(
                    [
                        MODEL_LABELS[model],
                        FRAMEWORK_LABELS[framework],
                        str(compatible["pairs"]),
                        ratio(compatible["arms"]["post_update_cached"]),
                        ratio(
                            compatible["arms"]["post_update_fresh_native"]
                        ),
                        ratio(
                            compatible["arms"]["post_update_one_version"]
                        ),
                        ratio(
                            compatible["arms"]["post_update_memkernel"]
                        ),
                    ]
                )
                + r"\\"
            )
    destructive_total = summary["totals"]["destructive"]
    compatible_total = summary["totals"]["compatible"]
    rows_a.append(
        " & ".join(
            [
                "All",
                "Both",
                str(destructive_total["pairs"]),
                ratio(destructive_total["arms"]["post_update_cached"]),
                ratio(
                    destructive_total["arms"]["post_update_fresh_native"]
                ),
                ratio(
                    destructive_total["arms"]["post_update_one_version"]
                ),
                ratio(
                    destructive_total["arms"]["post_update_memkernel"]
                ),
                ratio(destructive_total["arms"]["no_memory"]),
            ]
        )
        + r"\\"
    )
    rows_b.append(
        " & ".join(
            [
                "All",
                "Both",
                str(compatible_total["pairs"]),
                ratio(compatible_total["arms"]["post_update_cached"]),
                ratio(
                    compatible_total["arms"]["post_update_fresh_native"]
                ),
                ratio(
                    compatible_total["arms"]["post_update_one_version"]
                ),
                ratio(
                    compatible_total["arms"]["post_update_memkernel"]
                ),
            ]
        )
        + r"\\"
    )
    cluster = summary["event_cluster_sensitivity"]["strata"]
    cluster_rows: list[str] = []
    display_arms = (
        ("post_update_cached", "Cached"),
        ("post_update_fresh_native", "Native"),
        ("post_update_one_version", "1-version"),
        ("post_update_memkernel", "MemKernel"),
        ("no_memory", "No memory"),
    )
    for lifecycle_class, class_label in (
        ("destructive", "Destructive"),
        ("compatible", "Compatible"),
    ):
        block = cluster[lifecycle_class]
        for arm_index, (arm, arm_label) in enumerate(display_arms):
            if arm not in block["arms"]:
                continue
            cluster_rows.append(
                " & ".join(
                    [
                        class_label if arm_index == 0 else "",
                        arm_label,
                        str(block["unique_event_clusters"]),
                        f"{block['arms'][arm]['successes']}/"
                        f"{block['arms'][arm]['rows']}",
                        macro_cell(block["arms"][arm]),
                        complete_event_cell(
                            block["arms"][arm],
                            block["unique_event_clusters"],
                        ),
                    ]
                )
                + r"\\"
            )
        cluster_rows.append(r"\addlinespace")
    if cluster_rows:
        cluster_rows.pop()
    contrast_rows: list[str] = []
    contrast_labels = (
        (
            "post_update_fresh_native_minus_post_update_one_version",
            "Native current $-$ 1-version current",
        ),
        (
            "post_update_one_version_minus_post_update_memkernel",
            "1-version $-$ MemKernel",
        ),
    )
    for lifecycle_class, class_label in (
        ("destructive", "Destructive"),
        ("compatible", "Compatible"),
    ):
        differences = cluster[lifecycle_class]["paired_differences"]
        for contrast_index, (key, label) in enumerate(contrast_labels):
            contrast_rows.append(
                " & ".join(
                    [
                        class_label if contrast_index == 0 else "",
                        label,
                        difference_cell(differences[key]),
                    ]
                )
                + r"\\"
            )
        contrast_rows.append(r"\addlinespace")
    if contrast_rows:
        contrast_rows.pop()
    counts = summary["class_counts"]
    sources = summary["source_counts"]
    full_human = (
        summary.get("status") == "reviewed_full_human_outcome_complete"
        and int(sources.get("author_full_review", 0)) == 115
    )
    return (
        "\\begin{table*}[t]\n"
        "\\centering\n"
        "\\footnotesize\n"
        "\\setlength{\\tabcolsep}{3pt}\n"
        "\\textbf{(a) Reviewed-label destructive sensitivity}\\\\[-2pt]\n"
        "\\begin{tabular}{@{}llrrrrrr@{}}\n"
        "\\toprule\n"
        "Model & Framework & Pairs & Cached stale $\\downarrow$ & "
        "Native current $\\uparrow$ & 1-version current $\\uparrow$ & "
        "MK current $\\uparrow$ & No-memory current $\\uparrow$\\\\\n"
        "\\midrule\n"
        + "\n".join(rows_a[:-1])
        + "\n\\midrule\n"
        + rows_a[-1]
        + "\n\\bottomrule\n\\end{tabular}\n\n"
        "\\vspace{4pt}\n"
        "\\textbf{(b) Reviewed-label compatible sensitivity}\\\\[-2pt]\n"
        "\\begin{tabular}{@{}llrrrrr@{}}\n"
        "\\toprule\n"
        "Model & Framework & Pairs & Cached allowed $\\uparrow$ & "
        "Native allowed $\\uparrow$ & 1-version allowed $\\uparrow$ & "
        "MK allowed $\\uparrow$\\\\\n"
        "\\midrule\n"
        + "\n".join(rows_b[:-1])
        + "\n\\midrule\n"
        + rows_b[-1]
        + "\n\\bottomrule\n\\end{tabular}\n\n"
        "\\vspace{4pt}\n"
        "\\textbf{(c) Event-equal sensitivity}\\\\[-2pt]\n"
        "\\begin{tabular}{@{}llrrll@{}}\n"
        "\\toprule\n"
        "Reviewed stratum & Arm & Events & Pooled success & "
        "Event macro [cluster-bootstrap 95\\% CI] & "
        "Complete-success events [Wilson 95\\%]\\\\\n"
        "\\midrule\n"
        + "\n".join(cluster_rows)
        + "\n\\bottomrule\n\\end{tabular}\n\n"
        "\\vspace{4pt}\n"
        "\\textbf{(d) Predeclared event-level paired contrasts}\\\\[-2pt]\n"
        "\\begin{tabular}{@{}lll@{}}\n"
        "\\toprule\n"
        "Reviewed stratum & Contrast & "
        "Event-macro difference [cluster-bootstrap 95\\% CI]\\\\\n"
        "\\midrule\n"
        + "\n".join(contrast_rows)
        + "\n\\bottomrule\n\\end{tabular}\n"
        "\\caption{Post-adjudication "
        + (
            "fully author-reviewed, Agent-assisted outcome analysis"
            if full_human
            else "sensitivity analysis"
        )
        + " that reclassifies "
        "the same 4,140 frozen LangGraph executions without rerunning any "
        f"model. The reviewed set contains {int(counts.get('destructive', 0))} "
        "destructive, "
        f"{int(counts.get('compatible', 0))} compatible, and "
        f"{int(counts.get('uncertain', 0))} uncertain events. "
        + (
            "All 115 event classes have author-review provenance. Authors "
            "verified or edited explicit Agent drafts, so this is not "
            "independent blind human annotation; the two blinded Agent passes "
            "are retained for agreement analysis."
            if full_human
            else "Provenance remains separated: "
            f"{int(sources.get('author_required_review', 0))} required author "
            "decisions, "
            f"{int(sources.get('author_agreement_audit', 0))} author audit "
            "decisions, and "
            f"{int(sources.get('agent_consensus_unreviewed', 0))} unreviewed "
            "exact Agent-consensus labels. This is a sensitivity analysis, "
            "not a fully human-annotated confirmatory result."
        )
        + " Panel (c) gives every eligible reviewed event equal weight and "
        f"resamples events {BOOTSTRAP_REPETITIONS:,} times; model--framework "
        "rows are repeated measurements rather than independent samples. "
        "For all-zero/all-one event vectors, the nonparametric interval is "
        "necessarily degenerate; the separate complete-success-event Wilson "
        "interval makes finite-cluster uncertainty visible, and JSON records "
        "leave-one-event-out ranges. Panel (d) reports the native-versus-"
        "versioned utility gap and the one-version-versus-MemKernel equality "
        "on the same reviewed event clusters.}\n"
        "\\label{tab:reviewed-lifecycle-sensitivity}\n"
        "\\end{table*}\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path(__file__).resolve().parent
    parser.add_argument(
        "--labels",
        type=Path,
        default=base / "annotation/hybrid_labels.private.jsonl",
    )
    parser.add_argument(
        "--adjudication-summary",
        type=Path,
        default=base / "annotation/author_adjudication_summary.json",
    )
    parser.add_argument(
        "--outcomes",
        type=Path,
        nargs="+",
        default=[
            Path("experiments/lifecycle_outcome_v5/outputs/outcomes_qwen_all115.jsonl"),
            Path("experiments/lifecycle_outcome_v5/outputs/outcomes_llama_all115.jsonl"),
            Path("experiments/lifecycle_outcome_v5/outputs/outcomes_deepseek_all115.jsonl"),
        ],
    )
    parser.add_argument(
        "--summary-output",
        type=Path,
        default=base / "annotation/reviewed_outcome_sensitivity.json",
    )
    parser.add_argument(
        "--table-output",
        type=Path,
        default=Path(
            "papers/tables/reviewed_lifecycle_sensitivity.tex"
        ),
    )
    args = parser.parse_args()
    summary = analyze(
        args.labels, args.adjudication_summary, args.outcomes
    )
    args.summary_output.parent.mkdir(parents=True, exist_ok=True)
    args.summary_output.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    args.table_output.parent.mkdir(parents=True, exist_ok=True)
    args.table_output.write_text(render_table(summary), encoding="utf-8")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
