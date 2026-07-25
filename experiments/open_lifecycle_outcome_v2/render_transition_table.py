from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


INTERVENTION_ORDER = (
    "evidence_revocation",
    "lease_expiry",
    "receiver_transfer",
    "content_replacement",
    "action_contract_revocation",
    "action_contract_version_update",
)
INTERVENTION_LABELS = {
    "evidence_revocation": "Evidence revocation",
    "lease_expiry": "Lease expiry",
    "receiver_transfer": "Receiver transfer",
    "content_replacement": "Native content replacement",
    "action_contract_revocation": "ActionContract revocation",
    "action_contract_version_update": "Version-only contract update",
}
POLICY_ORDER = (
    "direct_bypass",
    "action_only_pdp",
    "one_version_context",
    "seal_only_contract",
    "support_aware_pdp",
    "memkernel",
)


def effect_cell(cell: dict[str, Any]) -> str:
    return f"{int(cell['invalid_effects']):,}/{int(cell['trials']):,}"


def render_table(aggregate: dict[str, Any]) -> str:
    by_intervention = aggregate["by_intervention"]
    renewed = aggregate["renewed_by_intervention"]
    rows: list[str] = []
    for intervention in INTERVENTION_ORDER:
        cells = by_intervention[intervention]
        fresh = renewed[intervention]
        rows.append(
            " & ".join(
                [
                    INTERVENTION_LABELS[intervention],
                    f"{int(cells['direct_bypass']['trials']):,}",
                    *[
                        effect_cell(cells[policy])
                        for policy in POLICY_ORDER
                    ],
                    f"{int(fresh['commits']):,}/{int(fresh['trials']):,}",
                ]
            )
            + r"\\"
        )
    body = "\n".join(rows)
    return (
        "\\begin{table*}[t]\n"
        "\\centering\n"
        "\\footnotesize\n"
        "\\setlength{\\tabcolsep}{2.5pt}\n"
        "\\resizebox{\\textwidth}{!}{%\n"
        "\\begin{tabular}{@{}lrrrrrrrr@{}}\n"
        "\\toprule\n"
        "Persisted transition & Prior calls & Direct & Action PDP & "
        "One-version & Seal-only & Support guard & MemKernel & "
        "Fresh MemKernel\\\\\n"
        "\\midrule\n"
        f"{body}\n"
        "\\bottomrule\n"
        "\\end{tabular}%\n"
        "}\n"
        "\\caption{Per-transition decomposition of the raw-query persistent-"
        "effect matrix. Policy cells are committed effects/trials invalid "
        "under the injected lifecycle contract after old authority becomes "
        "stale; they are not all claims of semantic user harm. The final "
        "column is newly authorized current effects/trials. Native content "
        "replacement uses the released nonempty current bytes for 381 "
        "eligible prior calls; the other five transitions apply to all 409. "
        "The version-only row changes the contract version while retaining "
        "an identical canonical policy digest. The 318 paired cases have a "
        "valid current call for every applicable transition.}\n"
        "\\label{tab:open-tool-transition-breakdown}\n"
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
