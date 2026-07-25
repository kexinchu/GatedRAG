from __future__ import annotations

import json
from pathlib import Path

from analyze_hierarchy_robustness import (
    DEFAULT_CALLS,
    DEFAULT_OUTPUT,
    DEFAULT_TABLE,
    DEFAULT_TRACES,
    analyze,
    read_jsonl,
    render_table,
)


def main() -> None:
    rebuilt = analyze(
        read_jsonl(DEFAULT_CALLS),
        read_jsonl([DEFAULT_TRACES]),
    )
    frozen = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    if rebuilt != frozen:
        raise SystemExit("hierarchy robustness JSON differs from frozen inputs")
    if render_table(frozen) != DEFAULT_TABLE.read_text(encoding="utf-8"):
        raise SystemExit("hierarchy robustness paper table differs")
    print(
        "PASS hierarchy robustness: 10 personas, 6 model/framework strata, "
        "2,426/2,426 paired composed decisions"
    )


if __name__ == "__main__":
    main()
