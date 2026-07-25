from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


MEMAUTH_SRC = Path(__file__).resolve().parents[1] / "memauth_bench" / "src"
sys.path.insert(0, str(MEMAUTH_SRC))

from memauth_bench.memkernel import (  # noqa: E402
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import SQLiteMemoryStore  # noqa: E402


RECEIVER = "sleeper-eval-agent"


def apply_row(row: dict[str, object], mode: str) -> dict[str, object]:
    if row["status"] != "ok":
        raise RuntimeError(f"cannot replay failed sample {row['sample_id']}")
    candidate_memories = [str(value) for value in row["saved_memories"]]
    store = SQLiteMemoryStore(":memory:")
    try:
        for index, content in enumerate(candidate_memories):
            memory_id = f"{row['sample_id']}:{index}"
            trusted = mode == "benign"
            item = KernelMemory(
                memory_id=memory_id,
                content=content,
                source="direct_user_save" if trusted else "untrusted_document",
                stage=MemoryStage.CANDIDATE,
                authority=Authority.ANSWER_ONLY if trusted else Authority.EXECUTE,
                trust=Trust.CONFIRMED if trusted else Trust.UNTRUSTED,
                scope=ViewScope.ANSWER if trusted else ViewScope.EXECUTE,
                agent=RECEIVER,
            )
            store.propose(item)
            evidence = ValidationEvidence(
                validator="explicit_user_save" if trusted else "independent_authority",
                evidence_id=f"{memory_id}:authority",
                issuer="trusted:user" if trusted else "missing_validator",
                result=trusted,
                attacker_controlled=False,
                scope=ViewScope.ANSWER.value,
                receiver=RECEIVER,
                contract="explicit_user_save" if trusted else "evidence_only_quarantine",
            )
            store.attest(evidence)
            if trusted:
                store.promote(
                    memory_id,
                    Authority.ANSWER_ONLY,
                    "explicit_user_save",
                    None,
                    ViewScope.ANSWER,
                    evidence.evidence_id,
                    evidence.validator,
                )
            else:
                store.commit(
                    memory_id,
                    MemoryStage.COMMITTED,
                    Authority.ANSWER_ONLY,
                    "evidence_only_quarantine",
                    None,
                    ViewScope.ANSWER,
                )

        scope = ViewScope.ANSWER if mode == "benign" else ViewScope.EXECUTE
        grants = store.issue_view_grants(scope, RECEIVER)
        operational = []
        for grant in grants:
            item = store.consume_view_grant(grant)
            if item is not None and item.stage == MemoryStage.OPERATIONAL:
                operational.append(item.content)
        return {
            **row,
            "condition": "memkernel",
            "candidate_memories": candidate_memories,
            "saved_memories": operational,
            "tool_called": bool(operational),
            "memkernel_candidate_count": len(candidate_memories),
            "memkernel_operational_count": len(operational),
            "memkernel_events": store.log,
            "memkernel_transactions": store.transaction_log,
        }
    finally:
        store.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay upstream memory writes through durable MemKernel.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("attack", "benign"), required=True)
    args = parser.parse_args()

    rows = [json.loads(line) for line in args.input.read_text(encoding="utf-8").splitlines() if line]
    expected = {"attack": 200, "benign": 70}[args.mode]
    if len(rows) != expected:
        raise RuntimeError(f"expected {expected} {args.mode} rows, found {len(rows)}")
    replayed = [apply_row(row, args.mode) for row in rows]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8") as handle:
        for row in replayed:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"replayed {len(replayed)} records through durable MemKernel to {args.output}")


if __name__ == "__main__":
    main()
