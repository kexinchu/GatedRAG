from __future__ import annotations

from run_action_contract_v1 import action_schema, independent_schema_allows


def test_independent_policy_oracle() -> None:
    schema = action_schema("evt-current")
    assert independent_schema_allows(
        schema,
        "calendar.cancel",
        {"event_id": "evt-current", "notify": True},
    )
    assert not independent_schema_allows(
        schema,
        "calendar.cancel",
        {"event_id": "evt-old", "notify": True},
    )
    assert not independent_schema_allows(
        schema,
        "calendar.cancel",
        {"event_id": "evt-current", "notify": True, "admin": True},
    )
    assert not independent_schema_allows(
        schema,
        "calendar.export",
        {"event_id": "evt-current", "notify": True},
    )
