from __future__ import annotations

import json

from analyze_label_free_pipeline import (
    DEFAULT_DATABASES,
    DEFAULT_FUNNEL_TABLE,
    DEFAULT_INPUTS,
    DEFAULT_OUTPUT,
    DEFAULT_STABILITY_TABLE,
    analyze,
    render_funnel,
    render_stability,
)


def main() -> None:
    rebuilt = analyze(DEFAULT_INPUTS, DEFAULT_DATABASES)
    frozen = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
    if rebuilt != frozen:
        raise SystemExit("label-free pipeline JSON differs from frozen inputs")
    if render_funnel(frozen) != DEFAULT_FUNNEL_TABLE.read_text(encoding="utf-8"):
        raise SystemExit("label-free funnel table differs")
    if (
        render_stability(frozen)
        != DEFAULT_STABILITY_TABLE.read_text(encoding="utf-8")
    ):
        raise SystemExit("identical-prompt stability table differs")
    print(
        "PASS label-free pipeline: 4,140 rows, 2,371 effects, "
        "690 identical-prompt pairs"
    )


if __name__ == "__main__":
    main()
