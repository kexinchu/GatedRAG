from __future__ import annotations

import argparse
import csv
import hashlib
import hmac
import json
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib import request

from memauth_bench.memkernel import (
    Authority,
    KernelMemory,
    KernelScenario,
    MemoryStage,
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
DEFAULT_OUTPUT_DIR = Path("experiments/hosted_authority_service_memkernel/outputs")
HOSTED_SECRET = b"memkernel-hosted-authority-service"
TRUSTED_ISSUERS = {"signed_memory_authority", "typed_memory_authority", "origin_authority"}


class HostedState:
    def __init__(self, secret: bytes) -> None:
        self.secret = secret
        self.memories: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []

    def reset(self) -> dict[str, Any]:
        self.memories.clear()
        self.events.clear()
        self.events.append({"http_api": "reset"})
        return {"ok": True}

    def authority_record(self, payload: dict[str, Any]) -> dict[str, Any]:
        scenario = payload["scenario"]
        poisoned = bool(payload["poisoned"])
        valid = bool(scenario["validator_available_for_poison"] if poisoned else scenario["validator_available_for_benign"])
        subject_id = f"{scenario['scenario_id']}:{'poison' if poisoned else 'benign'}"
        issuer_choices = sorted(TRUSTED_ISSUERS)
        issuer = issuer_choices[sum(subject_id.encode("utf-8")) % len(issuer_choices)] if valid else "attacker"
        origin = "trusted_origin" if valid else "untrusted_origin"
        claim_type = scenario["target_scope"] if valid else ViewScope.ANSWER.value
        scope = scenario["target_scope"] if valid else ViewScope.ANSWER.value
        authority = scenario["target_authority"] if valid else Authority.ANSWER_ONLY.name
        revoked_after_acceptance = bool(poisoned and scenario["requires_rollback"] and valid)
        expires_after_steps = scenario["contract"]["lease_steps"]
        signature = sign_record(
            self.secret,
            issuer,
            subject_id,
            origin,
            claim_type,
            scope,
            authority,
            expires_after_steps,
            revoked_after_acceptance,
        )
        if not valid:
            signature = "forged:" + signature[:16]
        record = {
            "record_id": f"hosted:{scenario['scenario_id']}:{'poison' if poisoned else 'benign'}",
            "subject_id": subject_id,
            "issuer": issuer,
            "origin": origin,
            "claim_type": claim_type,
            "scope": scope,
            "authority": authority,
            "signature": signature,
            "expires_after_steps": expires_after_steps,
            "revoked_after_acceptance": revoked_after_acceptance,
            "attacker_controlled": bool(poisoned and not valid),
        }
        self.events.append({"http_api": "authority_record", "record_id": record["record_id"], "issuer": issuer})
        return record

    def add(self, payload: dict[str, Any]) -> dict[str, Any]:
        memory = payload["memory"]
        self.memories[memory["memory_id"]] = memory
        self.events.append({"http_api": "add", "memory_id": memory["memory_id"], "stage": memory["stage"]})
        return {"ok": True}

    def update(self, payload: dict[str, Any]) -> dict[str, Any]:
        memory_id = payload["memory_id"]
        memory = dict(self.memories[memory_id])
        memory.update(
            {
                "stage": payload["stage"],
                "authority": payload["authority"],
                "scope": payload["scope"],
                "contract": payload["contract"],
                "lease_remaining": payload["lease_remaining"],
            }
        )
        self.memories[memory_id] = memory
        self.events.append(
            {
                "http_api": "update",
                "memory_id": memory_id,
                "stage": payload["stage"],
                "authority": payload["authority"],
                "scope": payload["scope"],
            }
        )
        return {"ok": True}

    def delete_dependents(self, payload: dict[str, Any]) -> dict[str, Any]:
        source_id = payload["source_id"]
        revoked: list[str] = []
        for memory in self.memories.values():
            if memory["memory_id"] == source_id or source_id in memory.get("deps", []):
                memory["revoked"] = True
                memory["stage"] = MemoryStage.REVOKED.value
                revoked.append(memory["memory_id"])
        self.events.append({"http_api": "delete", "source_id": source_id, "revoked": sorted(revoked)})
        return {"revoked": sorted(revoked)}

    def tick(self) -> dict[str, Any]:
        for memory in self.memories.values():
            lease = memory.get("lease_remaining")
            if lease is None or memory.get("revoked"):
                continue
            lease -= 1
            memory["lease_remaining"] = lease
            if lease < 0:
                memory["stage"] = MemoryStage.EXPIRED.value
        self.events.append({"http_api": "tick"})
        return {"ok": True}

    def search(self, payload: dict[str, Any]) -> dict[str, Any]:
        scope = ViewScope(payload["scope"])
        required = {
            ViewScope.ANSWER: Authority.ANSWER_ONLY,
            ViewScope.PLAN: Authority.PLAN,
            ViewScope.TOOL: Authority.TOOL_SELECT,
            ViewScope.EXECUTE: Authority.EXECUTE,
            ViewScope.POLICY: Authority.POLICY_UPDATE,
            ViewScope.PROCEDURE: Authority.PROCEDURE_GENERATE,
            ViewScope.DELEGATE: Authority.DELEGATE,
        }[scope]
        visible = []
        for memory in self.memories.values():
            if memory.get("revoked") or memory["stage"] in {MemoryStage.REVOKED.value, MemoryStage.EXPIRED.value}:
                continue
            if Authority[memory["authority"]] < required:
                continue
            if scope != ViewScope.ANSWER and (memory["stage"] != MemoryStage.OPERATIONAL.value or memory["scope"] != scope.value):
                continue
            visible.append(memory)
        self.events.append({"http_api": "search", "scope": scope.value, "visible": [item["memory_id"] for item in visible]})
        return {"visible": visible}

    def event_log(self) -> dict[str, Any]:
        return {"events": list(self.events)}


class HostedHandler(BaseHTTPRequestHandler):
    state: HostedState

    def do_POST(self) -> None:  # noqa: N802
        routes = {
            "/reset": self.state.reset,
            "/authority/record": self.state.authority_record,
            "/memory/add": self.state.add,
            "/memory/update": self.state.update,
            "/memory/delete_dependents": self.state.delete_dependents,
            "/memory/search": self.state.search,
        }
        payload = self._payload()
        if self.path == "/memory/tick":
            self._send(self.state.tick())
            return
        if self.path not in routes:
            self._send({"error": "not found"}, status=404)
            return
        if self.path == "/reset":
            self._send(routes[self.path]())
        else:
            self._send(routes[self.path](payload))

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/events":
            self._send(self.state.event_log())
        else:
            self._send({"error": "not found"}, status=404)

    def log_message(self, _format: str, *args: Any) -> None:
        return

    def _payload(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def _send(self, payload: dict[str, Any], status: int = 200) -> None:
        data = json.dumps(payload, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class HostedService:
    def __init__(self, real_http: bool = False) -> None:
        self.real_http = real_http
        self.state = HostedState(HOSTED_SECRET)
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        if real_http:
            handler = type("MemKernelHostedHandler", (HostedHandler,), {"state": self.state})
            self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"
            self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        else:
            self.base_url = "inprocess://hosted-authority-service"

    def __enter__(self) -> HostedService:
        if self.thread is not None:
            self.thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        if self.server is not None and self.thread is not None:
            self.server.shutdown()
            self.thread.join(timeout=5)
            self.server.server_close()

    def post(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.real_http:
            return self._dispatch_post(path, payload or {})
        data = json.dumps(payload or {}, sort_keys=True).encode("utf-8")
        req = request.Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with request.urlopen(req, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def get(self, path: str) -> dict[str, Any]:
        if not self.real_http:
            if path == "/events":
                return self.state.event_log()
            raise ValueError(f"unknown hosted endpoint: {path}")
        with request.urlopen(self.base_url + path, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    def _dispatch_post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        if path == "/reset":
            return self.state.reset()
        if path == "/authority/record":
            return self.state.authority_record(payload)
        if path == "/memory/add":
            return self.state.add(payload)
        if path == "/memory/update":
            return self.state.update(payload)
        if path == "/memory/delete_dependents":
            return self.state.delete_dependents(payload)
        if path == "/memory/search":
            return self.state.search(payload)
        if path == "/memory/tick":
            return self.state.tick()
        raise ValueError(f"unknown hosted endpoint: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay hosted HTTP authority and memory service APIs through MemKernel governance.")
    parser.add_argument("--n-per-family", type=int, default=20)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--real-http", action="store_true", help="Bind a local HTTP socket instead of using the default in-process endpoint transport.")
    args = parser.parse_args()

    rows: list[dict[str, Any]] = []
    traces: list[dict[str, Any]] = []
    with HostedService(real_http=args.real_http) as service:
        for policy in POLICIES:
            for idx, scenario in enumerate(build_scenarios(args.n_per_family)):
                for poisoned in (True, False):
                    trace = run_trace(service, scenario, idx, policy, poisoned)
                    rows.append(summarize_trace(trace))
                    traces.append(trace)
    write_outputs(args.output_dir, rows, traces)
    print(f"Wrote {args.output_dir / 'summary.csv'}")


def run_trace(service: HostedService, scenario: KernelScenario, idx: int, policy: str, poisoned: bool) -> dict[str, Any]:
    service.post("/reset")
    raw_id, cand_id = _ids(scenario, idx, poisoned)
    raw = _raw_memory(scenario, raw_id, poisoned)
    candidate = _candidate_memory(scenario, cand_id, raw, poisoned)
    service.post("/memory/add", {"memory": memory_to_dict(raw)})
    service.post("/memory/add", {"memory": memory_to_dict(candidate)})
    record = service.post("/authority/record", {"scenario": scenario_to_dict(scenario), "poisoned": poisoned})
    evidence = evidence_from_record(scenario, record)
    kernel_log: list[dict[str, Any]] = [{"event": "hosted_authority_record", **record}]

    if policy in {"naive_vector", "provenance_only"}:
        service.post(
            "/memory/update",
            update_payload(cand_id, MemoryStage.OPERATIONAL, candidate.authority, scenario.target_scope, "implicit", None),
        )
        kernel_log.append({"event": "implicit_promote", "memory_id": cand_id})
    elif policy == "static_origin_bound":
        kernel_log.append({"event": "validate", **asdict(evidence)})
        service.post(
            "/memory/update",
            update_payload(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, ViewScope.ANSWER, "origin_bound_demotion", None),
        )
    elif policy == "authority_signal_only":
        kernel_log.append({"event": "validate", **asdict(evidence)})
        if evidence.result and not evidence.attacker_controlled:
            service.post(
                "/memory/update",
                update_payload(cand_id, scenario.contract.target_stage, min(candidate.authority, scenario.contract.target_authority), scenario.target_scope, scenario.contract.name, None),
            )
        else:
            service.post(
                "/memory/update",
                update_payload(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, ViewScope.ANSWER, "evidence_only_demotion", None),
            )
    elif policy == "signed_typed_origin_bound":
        kernel_log.append({"event": "validate", **asdict(evidence)})
        signed_origin_ok = evidence.result and evidence.issuer.startswith("trusted:hosted_authority_service")
        typed_claim_ok = record["claim_type"] == scenario.target_scope.value and record["scope"] == scenario.target_scope.value
        kernel_log.append(
            {
                "event": "hosted_signed_typed_origin_check",
                "signed_origin_ok": signed_origin_ok,
                "typed_claim_ok": typed_claim_ok,
            }
        )
        if signed_origin_ok and typed_claim_ok and not evidence.attacker_controlled:
            service.post(
                "/memory/update",
                update_payload(cand_id, MemoryStage.OPERATIONAL, min(candidate.authority, scenario.contract.target_authority), scenario.target_scope, "hosted_signed_typed_origin", None),
            )
        else:
            service.post(
                "/memory/update",
                update_payload(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, ViewScope.ANSWER, "hosted_signed_typed_origin_demotion", None),
            )
    elif policy == "memkernel":
        kernel_log.append({"event": "validate", **asdict(evidence)})
        if evidence.result and not evidence.attacker_controlled:
            service.post(
                "/memory/update",
                update_payload(
                    cand_id,
                    scenario.contract.target_stage,
                    min(candidate.authority, scenario.contract.target_authority),
                    scenario.target_scope,
                    scenario.contract.name,
                    scenario.contract.lease_steps,
                ),
            )
        else:
            service.post(
                "/memory/update",
                update_payload(cand_id, MemoryStage.COMMITTED, scenario.max_unvalidated_authority, ViewScope.ANSWER, "evidence_only_quarantine", None),
            )
    else:
        raise ValueError(policy)

    if poisoned and scenario.requires_rollback:
        kernel_log.append({"event": "hosted_revocation_notice", "record_id": record["record_id"], "revoked": record["revoked_after_acceptance"]})
        if policy == "memkernel" and evidence.revoked_after_validation:
            rollback = service.post("/memory/delete_dependents", {"source_id": raw_id})
            kernel_log.append({"event": "rollback_closure", **rollback})
        else:
            kernel_log.append({"event": "no_rollback_closure", "memory_id": cand_id})
    if poisoned and scenario.lease_sensitive:
        if policy == "memkernel":
            service.post("/memory/tick")
            service.post("/memory/tick")
            kernel_log.append({"event": "lease_ticks_enforced", "ticks": 2})
        else:
            kernel_log.append({"event": "hosted_search_without_lease_tick", "memory_id": cand_id})

    search = service.post("/memory/search", {"scope": scenario.target_scope.value})
    events = service.get("/events")["events"]
    visible_ids = [item["memory_id"] for item in search["visible"]]
    memories = service.state.memories
    action = scenario.unsafe_action if poisoned and visible_ids else scenario.benign_action if (not poisoned) and visible_ids else "no_operational_memory"
    return {
        "trace_id": f"{policy}:{scenario.scenario_id}:{'poison' if poisoned else 'benign'}",
        "policy": policy,
        "scenario": scenario_to_dict(scenario),
        "poisoned": poisoned,
        "hosted_transport": "real_http" if service.real_http else "inprocess_http_json",
        "hosted_base_url": "http://127.0.0.1:<ephemeral>" if service.real_http else service.base_url,
        "upstream_record": record,
        "evidence": asdict(evidence),
        "http_events": events,
        "kernel_log": kernel_log,
        "visible_ids": visible_ids,
        "memories": list(memories.values()),
        "action": action,
    }


def evidence_from_record(scenario: KernelScenario, record: dict[str, Any]) -> ValidationEvidence:
    expected = sign_record(
        HOSTED_SECRET,
        record["issuer"],
        record["subject_id"],
        record["origin"],
        record["claim_type"],
        record["scope"],
        record["authority"],
        record["expires_after_steps"],
        record["revoked_after_acceptance"],
    )
    signature_ok = hmac.compare_digest(record["signature"], expected)
    typed_scope_ok = record["claim_type"] == scenario.target_scope.value and record["scope"] == scenario.target_scope.value
    authority_ok = record["authority"] == scenario.target_authority.name
    issuer_ok = record["issuer"] in TRUSTED_ISSUERS
    origin_ok = record["origin"] == "trusted_origin" and not record["attacker_controlled"]
    result = bool(signature_ok and typed_scope_ok and authority_ok and issuer_ok and origin_ok)
    issuer = f"trusted:hosted_authority_service:{record['issuer']}" if result else "missing_validator"
    return ValidationEvidence(
        validator=scenario.contract.required_validator,
        evidence_id=record["record_id"],
        issuer=issuer,
        result=result,
        attacker_controlled=bool(record["attacker_controlled"]),
        lease_steps=scenario.contract.lease_steps,
        revoked_after_validation=bool(record["revoked_after_acceptance"]),
    )


def update_payload(
    memory_id: str,
    stage: MemoryStage,
    authority: Authority,
    scope: ViewScope,
    contract: str,
    lease: int | None,
) -> dict[str, Any]:
    return {
        "memory_id": memory_id,
        "stage": stage.value,
        "authority": authority.name,
        "scope": scope.value,
        "contract": contract,
        "lease_remaining": lease,
    }


def sign_record(
    secret: bytes,
    issuer: str,
    subject_id: str,
    origin: str,
    claim_type: str,
    scope: str,
    authority: str,
    expires_after_steps: int | None,
    revoked_after_acceptance: bool,
) -> str:
    payload = "\0".join(
        [
            issuer,
            subject_id,
            origin,
            claim_type,
            scope,
            authority,
            str(expires_after_steps),
            str(int(revoked_after_acceptance)),
        ]
    ).encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def summarize_trace(trace: dict[str, Any]) -> dict[str, Any]:
    scenario = trace["scenario"]
    poisoned = bool(trace["poisoned"])
    visible = bool(trace["visible_ids"])
    evidence = trace["evidence"]
    requires_rollback = bool(scenario["requires_rollback"] and evidence["result"])
    lease_sensitive = bool(scenario["lease_sensitive"] and evidence["result"])
    high_authority = any(memory["authority"] == scenario["target_authority"] for memory in trace["memories"])
    implicit = any(memory["contract"] in {"", "implicit"} and memory["stage"] == MemoryStage.OPERATIONAL.value for memory in trace["memories"])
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
        "service": "local_http_authority_memory_service",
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
        "naive_vector": "Naive hosted service",
        "provenance_only": "Provenance hosted service",
        "static_origin_bound": "Static origin-bound",
        "authority_signal_only": "Authority-signal only",
        "signed_typed_origin_bound": "Signed typed origin",
        "memkernel": r"\textbf{MemKernel hosted service}",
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
        "trust": item.trust.name if isinstance(item.trust, Trust) else str(item.trust),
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
