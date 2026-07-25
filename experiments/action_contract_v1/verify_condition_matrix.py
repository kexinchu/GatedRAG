from __future__ import annotations

import json

from render_condition_matrix import (
    DEFAULT_OUTPUT,
    DEFAULT_TABLE,
    DEFAULT_TRACES,
    analyze,
    read_rows,
    render_table,
)


def main() -> None:
    rebuilt = analyze(read_rows(DEFAULT_TRACES))
    frozen = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    if rebuilt != frozen:
        raise SystemExit("ActionContract condition matrix JSON differs")
    if render_table(frozen) != DEFAULT_TABLE.read_text(encoding="utf-8"):
        raise SystemExit("ActionContract condition matrix table differs")
    print("PASS ActionContract condition matrix: 55 cells, 11,000 trials")


if __name__ == "__main__":
    main()
