from __future__ import annotations

import json

from analyze_hierarchy_robustness import DEFAULT_CALLS, read_jsonl
from analyze_paired_framework_coverage import (
    DEFAULT_OUTPUT,
    DEFAULT_TABLE,
    analyze,
    render_table,
)


def main() -> None:
    rebuilt = analyze(read_jsonl(DEFAULT_CALLS))
    frozen = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    if rebuilt != frozen:
        raise SystemExit("paired framework JSON differs from frozen inputs")
    if render_table(frozen) != DEFAULT_TABLE.read_text(encoding="utf-8"):
        raise SystemExit("paired framework paper table differs")
    print("PASS paired framework coverage: 345 event pairs, nine tests")


if __name__ == "__main__":
    main()
