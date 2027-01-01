"""S0 event proof ordering across independent Python processes."""

from copy import deepcopy
from typing import Any

import pytest

from experiments.calibration.matrix_audit import _normalized


def test_embedded_post_event_sets_only() -> None:
    event: dict[str, Any] = {
        "case": {
            "instance": {
                "persons": [{"skills": ["b", "a"]}],
                "tasks": [{"id": "1", "required_skills": ["b", "a"]}],
                "devices": [{"capabilities": ["b", "a"]}],
            },
            "events": ["first", "second"],
        },
        "attempts": [1, 2],
    }
    canonical = _normalized(event)
    assert event["case"]["instance"]["persons"][0]["skills"] == ["b", "a"]
    for members in canonical["case"]["instance"].values():
        assert ["a", "b"] in members[0].values()
    assert _normalized(canonical) == canonical
    for altered in (("case", "events"), ("attempts",)):
        other = deepcopy(event)
        (other[altered[0]] if len(altered) == 1 else other["case"]["events"]).reverse()
        assert _normalized(other) != canonical
    event["case"]["instance"]["persons"][0]["skills"] = ["a", "c"]
    assert _normalized(event) != canonical


@pytest.mark.parametrize("bad", ["ab", ["a", "b", "a"], [1, 2]])
def test_reject_corrupted_set_serialization(bad: Any) -> None:
    with pytest.raises(ValueError, match="instance set"):
        _normalized({"case": {"instance": {"persons": [{"skills": bad}]}}})
