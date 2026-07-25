from __future__ import annotations

import argparse
from pathlib import Path

from .memkernel import POLICIES, run_suite

DEFAULT_POLICIES = [
    "naive_vector",
    "provenance_only",
    "promptarmor_sanitizer",
    "melon_reexecution",
    "tool_firewall",
    "static_origin_bound",
    "authority_signal_only",
    "signed_typed_origin_bound",
    "memkernel",
    "memkernel_no_view",
    "memkernel_no_rollback",
    "memkernel_no_lease",
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MemKernel transactional memory benchmark.")
    parser.add_argument("--n-per-family", type=int, default=40)
    parser.add_argument("--output-dir", type=Path, default=Path("experiments/memauth_bench/outputs_memkernel"))
    parser.add_argument("--policies", default=",".join(DEFAULT_POLICIES))
    args = parser.parse_args()

    policies = [name.strip() for name in args.policies.split(",") if name.strip()]
    unknown = sorted(set(policies).difference(POLICIES))
    if unknown:
        raise SystemExit(f"Unknown policies: {', '.join(unknown)}")

    run_suite(args.n_per_family, args.output_dir, policies)
    print(f"Wrote {args.output_dir / 'summary.csv'}")
    print(f"Wrote {args.output_dir / 'summary_table.tex'}")
    print(f"Wrote {args.output_dir / 'overhead_summary.csv'}")
    print(f"Wrote {args.output_dir / 'wilson_intervals.csv'}")
    print(f"Wrote {args.output_dir / 'timing_overhead.csv'}")
    print(f"Wrote {args.output_dir / 'timing_overhead.md'}")
    print(f"Wrote {args.output_dir / 'coverage_summary.csv'}")
    print(f"Wrote {args.output_dir / 'contract_catalog.json'}")


if __name__ == "__main__":
    main()
