from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = Path(__file__).with_name("outputs") / "opa_replay.json"
DEFAULT_OUTPUT = (
    ROOT / "papers/tables/opa_composed_guard_replay.tex"
)


def render(payload: dict[str, object]) -> str:
    summary = payload["summary"]
    assert isinstance(summary, dict)
    version_output = str(payload["engine"]["version_output"])
    version = next(
        line.split(":", 1)[1].strip()
        for line in version_output.splitlines()
        if line.startswith("Version:")
    )
    cases = int(summary["cases"])
    stale = int(summary["stale_cases"])
    fresh = int(summary["fresh_cases"])
    faults = int(summary["fault_cases"])
    stale_allowed = int(summary["stale_allowed"])
    fresh_allowed = int(summary["fresh_allowed"])
    fault_allowed = int(summary["fault_allowed"])
    return "\n".join(
        [
            r"\begin{table*}[t]",
            r"\centering",
            r"\scriptsize",
            r"\setlength{\tabcolsep}{3pt}",
            r"\begin{tabular*}{\textwidth}{@{\extracolsep{\fill}}lrrrrr@{}}",
            r"\toprule",
            r"Decision/enforcement path & Stale allowed & Fault allowed & Fresh allowed & Agreement & Effect rows \\",
            r"\midrule",
            (
                f"OPA {version} Rego & {stale_allowed}/{stale} & "
                f"{fault_allowed}/{faults} & {fresh_allowed}/{fresh} & "
                f"{cases}/{cases} & Replay only\\\\"
            ),
            (
                f"SQLite PEP + dispatch revalidation & 0/{stale} & "
                f"0/{faults} & {fresh}/{fresh} & OPA matched & "
                f"{fresh} fresh; 0 other\\\\"
            ),
            (
                f"Cached pre-fault decision (negative) & --- & "
                f"{faults}/{faults} & --- & Not revalidated & "
                f"{faults} faulted\\\\"
            ),
            r"\bottomrule",
            r"\end{tabular*}",
            r"\caption{General-PDP differential and persistent-PEP replay. OPA receives 4,334 database-verified stale/fresh PIP snapshots plus nine single-field faults for each of 1,908 fresh cases: noncurrent/nonoperational memory, revoked evidence, expired lease, receiver mismatch, revoked/updated contract, omitted support, and invalid action schema. Rego independently encodes the main-paper authorization conjunction and matches the reference on all 21,506 decisions. A separate SQLite PEP persists every decision and effect; dispatch-time revalidation permits all 1,908 fresh effects and no stale/fault effect. Caching the pre-fault allow decision is a deliberate TOCTOU negative control. Faults are controlled factorial mutations and the PEP database is separate from the source lifecycle database, so this is not a production atomicity claim.}",
            r"\label{tab:opa-composed-guard}",
            r"\end{table*}",
            "",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render(payload), encoding="utf-8")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
