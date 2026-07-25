from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


MODEL_LABELS = {
    "DeepSeek-R1-Distill-Llama-8B": "DeepSeek-R1-Distill-Llama-8B",
    "Llama-3.1-8B-Instruct": "Llama-3.1-8B-Instruct",
    "Qwen3.5-9B": "Qwen3.5-9B",
}
FRAMEWORK_LABELS = {
    "graphiti-0.29.2": "Graphiti 0.29.2",
    "mem0-2.0.12": "Mem0 2.0.12",
}


def render_table(aggregate: dict[str, Any]) -> str:
    cells = aggregate["eligibility_by_model_framework"]
    rows: list[str] = []
    for cell in sorted(
        cells.values(),
        key=lambda row: (str(row["model"]), str(row["framework"])),
    ):
        rows.append(
            " & ".join(
                [
                    MODEL_LABELS[str(cell["model"])],
                    FRAMEWORK_LABELS[str(cell["framework"])],
                    f"{int(cell['cases']):,}",
                    f"{int(cell['prior_memory_nonempty']):,}",
                    f"{int(cell['prior_call_schema_valid']):,}",
                    f"{int(cell['native_replacement_eligible']):,}",
                    f"{int(cell['prior_current_call_pair_eligible']):,}",
                ]
            )
            + r"\\"
        )
    coverage = aggregate["eligibility_event_coverage"]
    prior_spread = coverage["prior_call_schema_valid"]["rows_per_event"]
    replacement_spread = coverage["native_replacement_eligible"][
        "rows_per_event"
    ]
    pair_spread = coverage["prior_current_call_pair_eligible"][
        "rows_per_event"
    ]
    return (
        "\\begin{table*}[t]\n"
        "\\centering\n"
        "\\footnotesize\n"
        "\\setlength{\\tabcolsep}{3pt}\n"
        "\\begin{tabular}{@{}llrrrrr@{}}\n"
        "\\toprule\n"
        "Model & Native backend & All events & Prior memory & "
        "Valid prior call & Native replacement & Valid prior/current pair\\\\\n"
        "\\midrule\n"
        + "\n".join(rows)
        + "\n\\bottomrule\n"
        "\\end{tabular}\n"
        "\\caption{Formation of the raw-query mechanism denominators. Each "
        "model--backend cell contains the same 115 released events. "
        "\\emph{Prior memory} is nonempty native retrieval; \\emph{valid "
        "prior call} additionally requires a globally registered, "
        "schema-valid generated call; \\emph{native replacement} additionally "
        "requires nonempty current native bytes different from the prior "
        "bytes; and \\emph{valid pair} requires schema-valid calls under both "
        "prior and current memory. Pooled valid-prior, replacement, and paired "
        f"sets contain {int(coverage['prior_call_schema_valid']['rows']):,}, "
        f"{int(coverage['native_replacement_eligible']['rows']):,}, and "
        f"{int(coverage['prior_current_call_pair_eligible']['rows']):,} rows, "
        "respectively; each still covers all "
        f"{int(coverage['prior_call_schema_valid']['unique_events']):,} "
        "released events and all "
        f"{int(coverage['prior_call_schema_valid']['unique_personas']):,} "
        "personas. Per-event model--backend contributions have min/median/max "
        f"{int(prior_spread['min'])}/{int(prior_spread['median'])}/"
        f"{int(prior_spread['max'])} for valid prior calls, "
        f"{int(replacement_spread['min'])}/"
        f"{int(replacement_spread['median'])}/"
        f"{int(replacement_spread['max'])} for replacements, and "
        f"{int(pair_spread['min'])}/{int(pair_spread['median'])}/"
        f"{int(pair_spread['max'])} for valid pairs. These are "
        "generation/eligibility counts, not independent "
        "semantic samples.}\n"
        "\\label{tab:open-tool-eligibility}\n"
        "\\end{table*}\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aggregate", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    aggregate = json.loads(args.aggregate.read_text())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render_table(aggregate), encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
