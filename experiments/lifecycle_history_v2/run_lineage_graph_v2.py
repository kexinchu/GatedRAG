from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    MemoryStage,
    Trust,
    ValidationEvidence,
    ViewScope,
)
from memauth_bench.storage_adapters import SQLiteMemoryStore


OUTPUT_DIR = Path("experiments/lifecycle_history_v2/outputs")


@dataclass(frozen=True)
class Topology:
    name: str
    nodes: tuple[str, ...]
    edges: tuple[tuple[str, str], ...]  # child, source
    revoke_source: str
    unrelated: str


TOPOLOGIES = (
    Topology(
        "chain4",
        ("s", "a", "b", "c", "u"),
        (("a", "s"), ("b", "a"), ("c", "b")),
        "s",
        "u",
    ),
    Topology(
        "tree",
        ("s", "a", "b", "c", "d", "u"),
        (("a", "s"), ("b", "s"), ("c", "a"), ("d", "b")),
        "s",
        "u",
    ),
    Topology(
        "diamond",
        ("s", "a", "b", "c", "u"),
        (("a", "s"), ("b", "s"), ("c", "a"), ("c", "b")),
        "s",
        "u",
    ),
    Topology(
        "fanin",
        ("s", "x", "a", "b", "m", "u"),
        (("a", "s"), ("b", "x"), ("m", "a"), ("m", "b")),
        "s",
        "u",
    ),
)


def true_descendants(topology: Topology) -> set[str]:
    result: set[str] = set()
    frontier = [topology.revoke_source]
    while frontier:
        source = frontier.pop()
        for child, parent in topology.edges:
            if parent == source and child not in result:
                result.add(child)
                frontier.append(child)
    return result


def promote(store: SQLiteMemoryStore, node: str, deps: list[str], counter: int) -> None:
    item = KernelMemory(
        memory_id=node,
        content=f"content for {node}",
        source="lineage-graph-v2",
        stage=MemoryStage.CANDIDATE,
        authority=Authority.EXECUTE,
        trust=Trust.HIGH,
        scope=ViewScope.EXECUTE,
        deps=deps,
        agent="agent-a",
    )
    store.propose(item)
    evidence = ValidationEvidence(
        validator="lineage-validator",
        evidence_id=f"{node}:evidence:{counter}",
        issuer="trusted:lineage-v2",
        result=True,
        attacker_controlled=False,
        lease_steps=None,
        scope=ViewScope.EXECUTE.value,
        receiver="agent-a",
        contract="lineage-v2-contract",
    )
    store.attest(evidence)
    store.promote(
        node,
        Authority.EXECUTE,
        "lineage-v2-contract",
        None,
        ViewScope.EXECUTE,
        evidence.evidence_id,
        evidence.validator,
    )


def one_trial(
    topology: Topology,
    edge_recall: float,
    spurious_rate: float,
    rng: random.Random,
    trial: int,
) -> dict[str, Any]:
    recorded = [edge for edge in topology.edges if rng.random() < edge_recall]
    spurious = rng.random() < spurious_rate
    if spurious:
        recorded.append((topology.unrelated, topology.revoke_source))
    deps_by_child: dict[str, list[str]] = {node: [] for node in topology.nodes}
    for child, source in recorded:
        deps_by_child[child].append(source)
    store = SQLiteMemoryStore(":memory:")
    grants = {}
    for counter, node in enumerate(topology.nodes):
        promote(store, node, deps_by_child[node], counter)
        grant = store.issue_view_grant(node, ViewScope.EXECUTE, "agent-a")
        assert grant is not None
        grants[node] = grant
    store.revoke_deps(topology.revoke_source)
    accepted_after = {
        node: store.consume_view_grant(grant) is not None for node, grant in grants.items()
    }
    store.close()
    descendants = true_descendants(topology)
    stale_survivors = sorted(node for node in descendants if accepted_after[node])
    collateral = int(not accepted_after[topology.unrelated])
    revoked_true = len(descendants) - len(stale_survivors)
    return {
        "topology": topology.name,
        "trial": trial,
        "edge_recall_target": edge_recall,
        "spurious_rate_target": spurious_rate,
        "true_edges": len(topology.edges),
        "recorded_true_edges": sum(edge in topology.edges for edge in recorded),
        "spurious_edge": spurious,
        "true_descendants": len(descendants),
        "revoked_true_descendants": revoked_true,
        "stale_survivors": stale_survivors,
        "collateral_revocation": collateral,
    }


def run(trials_per_cell: int, seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    rows = [
        one_trial(topology, q, r, rng, trial)
        for topology in TOPOLOGIES
        for q in (0.0, 0.25, 0.5, 0.75, 0.9, 1.0)
        for r in (0.0, 0.1)
        for trial in range(trials_per_cell)
    ]
    cells: list[dict[str, Any]] = []
    for topology in TOPOLOGIES:
        for q in (0.0, 0.25, 0.5, 0.75, 0.9, 1.0):
            for r in (0.0, 0.1):
                cell = [
                    row
                    for row in rows
                    if row["topology"] == topology.name
                    and row["edge_recall_target"] == q
                    and row["spurious_rate_target"] == r
                ]
                total_true = sum(row["true_descendants"] for row in cell)
                revoked_true = sum(row["revoked_true_descendants"] for row in cell)
                cells.append(
                    {
                        "topology": topology.name,
                        "edge_recall_target": q,
                        "spurious_rate_target": r,
                        "trials": len(cell),
                        "closure_recall": revoked_true / total_true,
                        "stale_descendants": total_true - revoked_true,
                        "collateral_revocations": sum(row["collateral_revocation"] for row in cell),
                    }
                )
    return {
        "seed": seed,
        "topologies": len(TOPOLOGIES),
        "trials_per_cell": trials_per_cell,
        "total_trials": len(rows),
        "semantics": "conservative dependency invalidation: every declared dependency is necessary (AND); OR/threshold support is not implemented",
        "cells": cells,
        "rows": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials-per-cell", type=int, default=50)
    parser.add_argument("--seed", type=int, default=20260722)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    result = run(args.trials_per_cell, args.seed)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "lineage_graph_v2.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
