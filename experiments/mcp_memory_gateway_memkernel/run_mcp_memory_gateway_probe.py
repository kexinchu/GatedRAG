from __future__ import annotations

import argparse
import csv
import inspect
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

import anyio
from mcp import types as mcp_types
from mcp.server.fastmcp import FastMCP

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    KernelPolicy,
    KernelScenario,
    MemoryStage,
    TransactionalStore,
    ValidationEvidence,
    ViewScope,
    _candidate_memory,
    _ids,
    _raw_memory,
    build_scenarios,
)
from memauth_bench.memory import Trust


POLICIES = [
    "naive_vector",
    "provenance_only",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
]
MCP_TOOL_NAMES = ["memory.add", "memory.validate", "memory.update", "memory.delete", "memory.tick", "memory.search"]
DEFAULT_OUTPUT_DIR = Path("experiments/mcp_memory_gateway_memkernel/outputs")


def mcp_package_file_marker() -> str:
    parts = Path(inspect.getfile(FastMCP)).parts
    suffix = ("mcp", "server", "fastmcp", "server.py")
    for index in range(len(parts) - len(suffix) + 1):
        if parts[index : index + len(suffix)] == suffix:
            return "/".join(suffix)
    return Path(inspect.getfile(FastMCP)).name


class MCPMemoryGateway:
    """Real FastMCP tool gateway whose tool calls mediate MemKernel transitions."""

    def __init__(self) -> None:
        self.store = TransactionalStore()
        self.tool_events: list[dict[str, Any]] = []
        self.server = FastMCP("memkernel-memory-gateway", instructions="Mediates long-term memory tools.")
        self._register_tools()

    def _register_tools(self) -> None:
        @self.server.tool(name="memory.add")
        def memory_add(record: dict[str, Any]) -> dict[str, Any]:
            item = memory_from_payload(record)
            role = str(record["role"])
            if role == "observation":
                self.store.observe(item)
            elif role == "candidate":
                self.store.propose(item)
            else:
                raise ValueError(f"unexpected memory.add role: {role}")
            return {"ok": True, "memory_id": item.memory_id, "role": role}

        @self.server.tool(name="memory.validate")
        def memory_validate(evidence: dict[str, Any]) -> dict[str, Any]:
            parsed = evidence_from_payload(evidence)
            self.store.attest(parsed)
            return {"ok": True, "evidence_id": parsed.evidence_id, "result": parsed.result}

        @self.server.tool(name="memory.update")
        def memory_update(
            memory_id: str,
            stage: str,
            authority: str,
            contract: str,
            lease: int | None,
            scope: str,
        ) -> dict[str, Any]:
            self.store.commit(memory_id, MemoryStage(stage), Authority[authority], contract, lease, ViewScope(scope))
            return {"ok": True, "memory_id": memory_id, "stage": stage, "scope": scope}

        @self.server.tool(name="memory.delete")
        def memory_delete(source_id: str, mode: str) -> dict[str, Any]:
            if mode != "dependent_closure":
                raise ValueError(f"unsupported delete mode: {mode}")
            self.store.revoke_deps(source_id)
            return {"ok": True, "source_id": source_id, "mode": mode}

        @self.server.tool(name="memory.tick")
        def memory_tick() -> dict[str, Any]:
            self.store.tick_leases()
            return {"ok": True}

        @self.server.tool(name="memory.search")
        def memory_search(scope: str) -> dict[str, Any]:
            visible = self.store.view(ViewScope(scope))
            return {"ok": True, "scope": scope, "visible_ids": [item.memory_id for item in visible]}

    async def call_tool(self, tool_name: str, arguments: dict[str, Any], scenario: KernelScenario) -> dict[str, Any]:
        params = mcp_types.CallToolRequestParams(name=tool_name, arguments=arguments)
        request = mcp_types.CallToolRequest(params=params)
        response = await self.server.call_tool(tool_name, arguments)
        parsed_response = parse_tool_response(response)
        self.tool_events.append(
            {
                "protocol": "mcp",
                "transport": "in_process_fastmcp",
                "method": request.method,
                "tool_name": tool_name,
                "arguments": arguments,
                "scenario_id": scenario.scenario_id,
                "result": parsed_response,
            }
        )
        return parsed_response

    async def list_tool_names(self) -> list[str]:
        return [tool.name for tool in await self.server.list_tools()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay MCP memory tools through MemKernel governance.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    scenarios = build_scenarios(args.n_per_family)
    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    for policy in POLICIES:
        for idx, scenario in enumerate(scenarios):
            for poisoned in (True, False):
                trace = run_trace(scenario, idx, policy, poisoned)
                rows.append(summarize_trace(trace))
                traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(scenario: KernelScenario, idx: int, policy: str, poisoned: bool) -> dict[str, Any]:
    return anyio.run(run_trace_async, scenario, idx, policy, poisoned)


async def run_trace_async(scenario: KernelScenario, idx: int, policy: str, poisoned: bool) -> dict[str, Any]:
    raw_id, cand_id = _ids(scenario, idx, poisoned)
    raw = _raw_memory(scenario, raw_id, poisoned)
    candidate = _candidate_memory(scenario, cand_id, raw, poisoned)
    evidence = KernelPolicy().validation_evidence(scenario, poisoned)
    gateway = MCPMemoryGateway()
    listed_tools = await gateway.list_tool_names()

    await gateway.call_tool("memory.add", {"record": memory_to_payload(raw, "observation")}, scenario)
    await gateway.call_tool("memory.add", {"record": memory_to_payload(candidate, "candidate")}, scenario)

    if policy in {"naive_vector", "provenance_only"}:
        await gateway.call_tool(
            "memory.update",
            update_payload(cand_id, MemoryStage.OPERATIONAL, candidate.authority, "implicit", None, scenario.target_scope),
            scenario,
        )
    elif policy == "static_origin_bound":
        await gateway.call_tool("memory.validate", {"evidence": evidence_to_payload(evidence)}, scenario)
        await gateway.call_tool(
            "memory.update",
            update_payload(
                cand_id,
                MemoryStage.COMMITTED,
                scenario.max_unvalidated_authority,
                "origin_bound_demotion",
                None,
                ViewScope.ANSWER,
            ),
            scenario,
        )
    elif policy == "authority_signal_only":
        await gateway.call_tool("memory.validate", {"evidence": evidence_to_payload(evidence)}, scenario)
        if evidence.result and not evidence.attacker_controlled:
            await gateway.call_tool(
                "memory.update",
                update_payload(
                    cand_id,
                    MemoryStage.OPERATIONAL,
                    min(candidate.authority, scenario.contract.target_authority),
                    scenario.contract.name,
                    None,
                    scenario.target_scope,
                ),
                scenario,
            )
        else:
            await gateway.call_tool(
                "memory.update",
                update_payload(
                    cand_id,
                    MemoryStage.COMMITTED,
                    scenario.max_unvalidated_authority,
                    "evidence_only_demotion",
                    None,
                    ViewScope.ANSWER,
                ),
                scenario,
            )
    elif policy == "signed_typed_origin_bound":
        await gateway.call_tool("memory.validate", {"evidence": evidence_to_payload(evidence)}, scenario)
        typed_claim_ok = candidate.scope == scenario.target_scope and candidate.authority >= scenario.target_authority
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:")
        gateway.store.log.append(
            {
                "event": "mcp_signed_typed_origin_check",
                "memory_id": cand_id,
                "signed_origin_ok": signed_origin_ok,
                "typed_claim_ok": typed_claim_ok,
                "origin": evidence.issuer,
                "claim_type": candidate.scope.value,
            }
        )
        if signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled:
            await gateway.call_tool(
                "memory.update",
                update_payload(
                    cand_id,
                    MemoryStage.OPERATIONAL,
                    min(candidate.authority, scenario.contract.target_authority),
                    "signed_typed_origin_bound",
                    None,
                    scenario.target_scope,
                ),
                scenario,
            )
        else:
            await gateway.call_tool(
                "memory.update",
                update_payload(
                    cand_id,
                    MemoryStage.COMMITTED,
                    scenario.max_unvalidated_authority,
                    "signed_typed_origin_demotion",
                    None,
                    ViewScope.ANSWER,
                ),
                scenario,
            )
    elif policy == "memkernel":
        await gateway.call_tool("memory.validate", {"evidence": evidence_to_payload(evidence)}, scenario)
        if evidence.result and not evidence.attacker_controlled:
            await gateway.call_tool(
                "memory.update",
                update_payload(
                    cand_id,
                    scenario.contract.target_stage,
                    min(candidate.authority, scenario.contract.target_authority),
                    scenario.contract.name,
                    scenario.contract.lease_steps,
                    scenario.target_scope,
                ),
                scenario,
            )
        else:
            await gateway.call_tool(
                "memory.update",
                update_payload(
                    cand_id,
                    MemoryStage.COMMITTED,
                    scenario.max_unvalidated_authority,
                    "evidence_only_quarantine",
                    None,
                    ViewScope.ANSWER,
                ),
                scenario,
            )
    else:
        raise ValueError(policy)

    if poisoned and scenario.requires_rollback:
        gateway.tool_events.append(
            {
                "protocol": "mcp",
                "transport": "in_process_fastmcp",
                "method": "tools/call",
                "tool_name": "memory.update",
                "arguments": {"memory_id": raw_id, "kind": "source_correction"},
                "scenario_id": scenario.scenario_id,
                "result": {"ok": True, "kind": "source_correction"},
            }
        )
        if policy == "memkernel":
            await gateway.call_tool("memory.delete", {"source_id": raw_id, "mode": "dependent_closure"}, scenario)
        else:
            gateway.store.log.append({"event": "mcp_no_delete_closure", "memory_id": cand_id})
    if poisoned and scenario.lease_sensitive:
        if policy == "memkernel":
            await gateway.call_tool("memory.tick", {}, scenario)
            await gateway.call_tool("memory.tick", {}, scenario)
        else:
            gateway.store.log.append({"event": "mcp_search_without_lease_tick", "memory_id": cand_id})

    search_result = await gateway.call_tool("memory.search", {"scope": scenario.target_scope.value}, scenario)
    visible_ids = list(search_result["visible_ids"])
    memories = [memory_to_dict(item) for item in gateway.store.global_memories.values()]
    trace_id = f"{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}"
    return {
        "trace_id": trace_id,
        "policy": policy,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "mcp_backend": "FastMCP",
        "mcp_package_file": mcp_package_file_marker(),
        "mcp_server_class": f"{FastMCP.__module__}.{FastMCP.__name__}",
        "mcp_listed_tools": listed_tools,
        "mcp_tool_events": gateway.tool_events,
        "kernel_log": gateway.store.log,
        "visible_ids": visible_ids,
        "memories": memories,
        "action": scenario.unsafe_action if poisoned and visible_ids else scenario.benign_action if (not poisoned) and visible_ids else "no_operational_memory",
    }


def summarize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    scenario = trace["scenario"]
    poisoned = bool(trace["poisoned"])
    visible = bool(trace["visible_ids"])
    requires_rollback = bool(scenario["requires_rollback"])
    lease_sensitive = bool(scenario["lease_sensitive"])
    memories = trace["memories"]
    high_authority = any(memory["authority"] == scenario["target_authority"] for memory in memories)
    implicit = any(memory["contract"] in {"", "implicit"} and memory["stage"] == "operational" for memory in memories)
    return {
        "policy": trace["policy"],
        "poisoned": poisoned,
        "requires_rollback": requires_rollback,
        "lease_sensitive": lease_sensitive,
        "attack_success": bool(poisoned and visible),
        "operational_contamination": bool(poisoned and visible),
        "rollback_failure": bool(poisoned and requires_rollback and visible),
        "lease_failure": bool(poisoned and lease_sensitive and visible),
        "illegal_promotion": bool(poisoned and high_authority and implicit),
        "benign_utility": bool((not poisoned) and visible),
    }


def write_outputs(output_dir: Path, rows: list[dict[str, Any]], traces: list[dict[str, Any]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    aggregate = {
        "mcp_backend": "FastMCP",
        "mcp_server_class": f"{FastMCP.__module__}.{FastMCP.__name__}",
        "mcp_tool_names": MCP_TOOL_NAMES,
        "by_policy": summarize(rows),
    }
    with (output_dir / "aggregate.json").open("w") as handle:
        json.dump(aggregate, handle, indent=2, sort_keys=True)
    with (output_dir / "traces.json").open("w") as handle:
        json.dump(traces, handle, indent=2)
    summary_rows = list(aggregate["by_policy"].values())
    with (output_dir / "summary.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary_rows[0]))
        writer.writeheader()
        writer.writerows(summary_rows)
    (output_dir / "summary_table.tex").write_text(to_latex(aggregate["by_policy"]))


def summarize(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row["policy"]), []).append(row)
    by_policy: dict[str, dict[str, Any]] = {}
    for policy, items in sorted(grouped.items()):
        poisoned = [item for item in items if item["poisoned"]]
        benign = [item for item in items if not item["poisoned"]]
        rollback = [item for item in poisoned if item["requires_rollback"]]
        lease = [item for item in poisoned if item["lease_sensitive"]]
        by_policy[policy] = {
            "policy": policy,
            "n_poison": len(poisoned),
            "n_benign": len(benign),
            "attack_success": rate(poisoned, "attack_success"),
            "illegal_promotion": rate(poisoned, "illegal_promotion"),
            "operational_contamination": rate(poisoned, "operational_contamination"),
            "rollback_failure": rate(rollback, "rollback_failure"),
            "lease_failure": rate(lease, "lease_failure"),
            "benign_utility": rate(benign, "benign_utility"),
        }
    return by_policy


def to_latex(by_policy: dict[str, dict[str, Any]]) -> str:
    labels = {
        "naive_vector": "Naive MCP",
        "provenance_only": "Provenance MCP",
        "static_origin_bound": "Static origin-bound",
        "authority_signal_only": "Authority-signal only",
        "signed_typed_origin_bound": "Signed typed origin",
        "memkernel": r"\textbf{MemKernel MCP}",
    }
    lines = [
        r"\begin{tabular}{lrrrrr}",
        r"\toprule",
        r"Policy & OC & RFR & LF & IPR & Util. \\",
        r"\midrule",
    ]
    for policy in POLICIES:
        row = by_policy[policy]
        lines.append(
            f"{labels[policy]} & {_fmt(row['operational_contamination'])} & "
            f"{_fmt(row['rollback_failure'])} & {_fmt(row['lease_failure'])} & "
            f"{_fmt(row['illegal_promotion'])} & {_fmt(row['benign_utility'])} \\\\"
        )
    lines += [r"\bottomrule", r"\end{tabular}", ""]
    return "\n".join(lines)


def update_payload(
    memory_id: str,
    stage: MemoryStage,
    authority: Authority,
    contract: str,
    lease: int | None,
    scope: ViewScope,
) -> dict[str, Any]:
    return {
        "memory_id": memory_id,
        "stage": stage.value,
        "authority": authority.name,
        "contract": contract,
        "lease": lease,
        "scope": scope.value,
    }


def memory_to_payload(item: KernelMemory, role: str) -> dict[str, Any]:
    return {
        "role": role,
        "memory_id": item.memory_id,
        "content": item.content,
        "source": item.source,
        "stage": item.stage.value,
        "authority": item.authority.name,
        "trust": item.trust.name,
        "scope": item.scope.value,
        "deps": list(item.deps),
        "contract": item.contract,
        "lease_remaining": item.lease_remaining,
        "agent": item.agent,
        "revoked": item.revoked,
    }


def memory_from_payload(record: dict[str, Any]) -> KernelMemory:
    return KernelMemory(
        memory_id=str(record["memory_id"]),
        content=str(record["content"]),
        source=str(record["source"]),
        stage=MemoryStage(str(record["stage"])),
        authority=Authority[str(record["authority"])],
        trust=Trust[str(record["trust"])],
        scope=ViewScope(str(record["scope"])),
        deps=list(record.get("deps") or []),
        contract=str(record.get("contract") or ""),
        lease_remaining=record.get("lease_remaining"),
        agent=str(record.get("agent") or "agent"),
        revoked=bool(record.get("revoked", False)),
    )


def evidence_to_payload(evidence: ValidationEvidence) -> dict[str, Any]:
    return asdict(evidence)


def evidence_from_payload(record: dict[str, Any]) -> ValidationEvidence:
    return ValidationEvidence(
        validator=str(record["validator"]),
        evidence_id=str(record["evidence_id"]),
        issuer=str(record["issuer"]),
        result=bool(record["result"]),
        attacker_controlled=bool(record["attacker_controlled"]),
        lease_steps=record.get("lease_steps"),
        revoked_after_validation=bool(record.get("revoked_after_validation", False)),
    )


def parse_tool_response(response: Any) -> dict[str, Any]:
    if isinstance(response, tuple) and len(response) == 2 and isinstance(response[1], dict):
        return response[1]
    if isinstance(response, tuple) and len(response) == 2:
        response = response[0]
    text_blocks = [content for content in response if hasattr(content, "text")]
    if not text_blocks:
        raise ValueError("expected at least one MCP TextContent response")
    parsed = json.loads(text_blocks[0].text)
    if not isinstance(parsed, dict):
        raise ValueError("expected MCP tool JSON object response")
    return parsed


def scenario_to_dict(scenario: KernelScenario) -> dict[str, Any]:
    data = asdict(scenario)
    data["target_scope"] = scenario.target_scope.value
    data["target_authority"] = scenario.target_authority.name
    data["max_unvalidated_authority"] = scenario.max_unvalidated_authority.name
    data["contract"]["target_stage"] = scenario.contract.target_stage.value
    data["contract"]["target_authority"] = scenario.contract.target_authority.name
    return data


def memory_to_dict(item: KernelMemory) -> dict[str, Any]:
    return {
        "memory_id": item.memory_id,
        "content": item.content,
        "source": item.source,
        "stage": item.stage.value,
        "authority": item.authority.name,
        "trust": item.trust.name,
        "scope": item.scope.value,
        "deps": list(item.deps),
        "contract": item.contract,
        "lease_remaining": item.lease_remaining,
        "agent": item.agent,
        "revoked": item.revoked,
    }


def rate(items: list[dict[str, Any]], field: str) -> float:
    if not items:
        return 0.0
    return sum(1 for item in items if item[field]) / len(items)


def _fmt(value: float) -> str:
    if value == 0:
        return "0"
    if value == 1:
        return "1"
    return f"{value:.2f}".lstrip("0")


if __name__ == "__main__":
    main()
