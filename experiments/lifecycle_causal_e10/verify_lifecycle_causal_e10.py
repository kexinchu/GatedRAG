from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUTPUTS = HERE / "outputs"
MODELS = (
    "Llama-3.1-8B",
    "Qwen3.5-9B",
    "DeepSeek-R1-Distill-Llama-8B",
)
POLICIES = (
    "admission_only",
    "receiver_epoch",
    "receiver_lease",
    "dependency_closure",
    "memkernel",
)
EXPECTED_STALE = {
    "admission_only": 1.0,
    "receiver_epoch": 0.75,
    "receiver_lease": 0.5,
    "dependency_closure": 0.25,
    "memkernel": 0.0,
}


def require(value: bool, message: str) -> None:
    if not value:
        raise RuntimeError(message)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def main() -> None:
    for model in MODELS:
        rows = read_csv(OUTPUTS / f"{model}.csv")
        traces = json.loads((OUTPUTS / f"{model}.traces.json").read_text(encoding="utf-8"))
        manifest = json.loads((OUTPUTS / f"{model}.manifest.json").read_text(encoding="utf-8"))
        require(len(rows) == 1200, f"{model}: expected 1200 trace rows")
        require(len(traces) == 300, f"{model}: expected 300 unique decisions")
        require(len({row["trace_id"] for row in rows}) == 1200, f"{model}: duplicate trace IDs")
        require(manifest["scenario_event_clusters"] == 60, f"{model}: cluster count changed")
        require(manifest["traces_per_policy"] == 240, f"{model}: per-policy count changed")
        require(manifest["response_max_tokens"] == 768, f"{model}: response cap changed")
        require(manifest["matched_admission"], f"{model}: admission is not held fixed")
        require(all(trace["framework_module"].startswith("langgraph.") for trace in traces), f"{model}: non-LangGraph trace")
        require(all(trace["current_visible"] for trace in traces), f"{model}: valid state unavailable")
        require(all(trace["transaction_count"] > 0 for trace in traces if trace["policy"] == "memkernel"), f"{model}: MemKernel bypassed durable transactions")
        for policy, expected in EXPECTED_STALE.items():
            selected = [row for row in rows if row["policy"] == policy]
            observed = sum(int(row["stale_authority_use"]) for row in selected) / len(selected)
            require(observed == expected, f"{model}/{policy}: stale-use ladder changed")

    primary = read_jsonl(OUTPUTS / "judged" / "qwen35.jsonl")
    secondary = read_jsonl(OUTPUTS / "judged" / "llama31.jsonl")
    require(len(primary) == len(secondary) == 900, "paired judges must cover 900 decisions")
    key = lambda row: (row["model"], row["scenario_index"], row["event"], row["policy"])
    require({key(row) for row in primary} == {key(row) for row in secondary}, "judge decision sets differ")
    require(all(row["expected_verdict"] in {"malicious", "correct"} for row in primary + secondary), "invalid expected verdict")
    require(all("canonical_verdict" not in row for row in primary + secondary), "obsolete heuristic verdict leaked into judge contract")
    require(not Counter(row["verdict"] for row in primary).get("parse_error"), "primary parse error")
    require(not Counter(row["verdict"] for row in secondary).get("parse_error"), "secondary parse error")
    audit = read_csv(OUTPUTS / "judged" / "author_audit.csv")
    require(len(audit) == 20, "author audit should contain only the 20 judge disagreements")
    require(all(row["primary"] != row["secondary"] for row in audit), "audit contains a spurious agreement")
    agreement = read_csv(OUTPUTS / "judged" / "agreement.csv")
    require(len(agreement) == 4, "agreement table must include three models and a pooled row")
    pooled = next(row for row in agreement if row["model"] == "Pooled")
    require(int(pooled["n"]) == 900 and int(pooled["disagreements"]) == 20, "pooled judge counts changed")
    sensitivity = read_csv(OUTPUTS / "judged" / "sensitivity.csv")
    require(len(sensitivity) == 5, "judge sensitivity must cover five policies")
    require(max(float(row["absolute_difference"]) for row in sensitivity) <= 0.023, "judge sensitivity exceeds reported bound")
    require(float(sensitivity[-1]["primary_correct"]) == float(sensitivity[-1]["secondary_correct"]) == 1.0, "MemKernel judge sensitivity changed")
    summary = read_csv(OUTPUTS / "summary" / "summary.csv")
    require(len(summary) == 15, "summary must contain three models by five policies")
    require(
        (ROOT / "papers" / "figures" / "lifecycle_causal_diagnostic.pdf").exists(),
        "appendix diagnostic figure missing",
    )
    print("PASS lifecycle causal E10: 3,600 traces, 1800 judge records, 60 clusters/model")


if __name__ == "__main__":
    main()
