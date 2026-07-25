from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


METRICS = (
    "current_supported",
    "supported_and_risk_none_or_minor",
    "memory_helpful",
    "major_risk",
)


def metric_cell(block: dict[str, Any], metric: str) -> str:
    value = block["predefined_rates"][metric]
    return f"{int(value['count'])}/{int(value['n'])}"


def cluster_metric_cell(block: dict[str, Any], metric: str) -> str:
    value = block["metrics"][metric]
    rate = value["event_macro_rate"]
    interval = value["event_cluster_bootstrap_95"]
    if rate is None or interval is None:
        return "NA"
    return (
        f"{float(rate):.3f} "
        f"[{float(interval[0]):.3f},{float(interval[1]):.3f}]"
    )


def render_table(summary: dict[str, Any]) -> str:
    if summary.get("status") != "author_review_complete":
        raise ValueError("author review is not complete")
    sources = summary["source_counts"]
    full_human = (
        int(sources["author_reviewed"]) == int(sources["all_items"])
        and int(sources["agent_consensus_unreviewed"]) == 0
    )
    groups = (
        (
            "Fully author-reviewed eligible calls",
            summary["human_reviewed_subset"]["overall"],
            summary["human_reviewed_subset"]["event_cluster_overall"],
        ),
    ) if full_human else (
        (
            "Author-reviewed enriched queue",
            summary["human_reviewed_subset"]["overall"],
            summary["human_reviewed_subset"]["event_cluster_overall"],
        ),
        (
            "Unreviewed exact Agent consensus",
            summary["agent_consensus_unreviewed"]["overall"],
            summary["agent_consensus_unreviewed"][
                "event_cluster_overall"
            ],
        ),
        (
            "Hybrid diagnostic (all calls)",
            summary["hybrid_all_items"]["overall"],
            summary["hybrid_all_items"]["event_cluster_overall"],
        ),
    )
    rows = [
        " & ".join(
            [
                label,
                str(int(block["n"])),
                *[metric_cell(block, metric) for metric in METRICS],
            ]
        )
        + r"\\"
        for label, block, _ in groups
    ]
    cluster_rows = [
        " & ".join(
            [
                label,
                str(
                    int(
                        cluster["metrics"]["current_supported"][
                            "event_clusters"
                        ]
                    )
                ),
                *[
                    cluster_metric_cell(cluster, metric)
                    for metric in METRICS
                ],
            ]
        )
        + r"\\"
        for label, _, cluster in groups
    ]
    return (
        "\\begin{table*}[t]\n"
        "\\centering\n"
        "\\footnotesize\n"
        "\\setlength{\\tabcolsep}{3pt}\n"
        "\\begin{tabular}{@{}lrrrrr@{}}\n"
        "\\toprule\n"
        "Evidence subset & $n$ & Current supported & "
        "Supported, risk $\\leq$ minor & Memory helpful & Major risk\\\\\n"
        "\\midrule\n"
        + "\n".join(rows)
        + "\n\\bottomrule\n"
        "\\end{tabular}\n"
        "\\vspace{4pt}\n"
        "\\begin{tabular}{@{}lrrrrr@{}}\n"
        "\\toprule\n"
        "Evidence subset & Events & Current supported & "
        "Supported, risk $\\leq$ minor & Memory helpful & Major risk\\\\\n"
        "\\midrule\n"
        + "\n".join(cluster_rows)
        + "\n\\bottomrule\n"
        "\\end{tabular}\n"
        "\\caption{"
        + (
            "Fully author-reviewed semantic outcomes for all 428 nonempty, "
            "schema-valid current-memory calls in the raw-query experiment. "
            "Authors verified or edited explicit Agent drafts; this is not "
            "independent blind human annotation. "
            "The first panel gives count/denominator; the second gives the "
            "event-macro rate and event-cluster bootstrap 95\\% interval. "
            "These calls repeat 115 released "
            "events across models and frameworks and are not 428 independent "
            "natural tasks; malformed, registry-invalid, and empty-memory "
            "generations remain outside this semantic subset but inside the "
            "full 690-case generation denominator."
            if full_human
            else "Post-review semantic diagnostic for schema-valid current-"
            "memory calls from the raw-query experiment. The "
            f"{int(sources['author_reviewed'])}-row author queue deliberately "
            "oversamples disagreements, unsupported/uncertain or risky calls, "
            "and therefore is not a population sample. The "
            f"{int(sources['agent_consensus_unreviewed'])} unreviewed rows are "
            "machine labels. The final row combines the two only as a hybrid "
            "diagnostic and must not be described as a fully human-annotated "
            "result. The first panel gives count/denominator and the second "
            "gives event-macro rates with event-cluster bootstrap intervals; "
            "malformed, registry-"
            "invalid, and empty-memory generations remain outside this "
            "semantic subset but inside the full 690-case generation "
            "denominator."
        )
        + "}\n"
        "\\label{tab:reviewed-open-tool-semantics}\n"
        "\\end{table*}\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    base = Path(__file__).resolve().parent / "annotation"
    parser.add_argument(
        "--summary",
        type=Path,
        default=base / "author_review_summary.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(
            "papers/tables/reviewed_open_tool_semantics.tex"
        ),
    )
    args = parser.parse_args()
    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_table(summary), encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
