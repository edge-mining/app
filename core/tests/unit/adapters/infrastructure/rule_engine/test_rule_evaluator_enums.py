"""Tests for rule conditions on enum fields of the decisional context."""

from enum import Enum
from types import SimpleNamespace

import pytest

from edge_mining.adapters.infrastructure.rule_engine.custom.helpers import RuleEvaluator
from edge_mining.domain.miner.common import MinerStatus
from edge_mining.domain.miner.value_objects import MinerStateSnapshot


class Level(Enum):
    """An enum with non-string values."""

    LOW = 1
    HIGH = 2


def context(status: MinerStatus = MinerStatus.ON, level: Level = Level.HIGH):
    return SimpleNamespace(miner_state=MinerStateSnapshot(status=status), level=level, other_status=status)


def matches(ctx, field: str, operator: str, value) -> bool:
    return RuleEvaluator.evaluate_rule_conditions(ctx, {"field": field, "operator": operator, "value": value})


@pytest.mark.parametrize(
    "operator, value, expected",
    [
        ("eq", "on", True),
        ("eq", "off", False),
        ("ne", "on", False),
        ("ne", "off", True),
        ("in", ["on", "starting"], True),
        ("in", ["off", "error"], False),
        ("not_in", ["off", "error"], True),
        ("not_in", ["on"], False),
    ],
)
def test_miner_status_compared_by_value(operator, value, expected):
    assert matches(context(), "miner_state.status", operator, value) is expected


@pytest.mark.parametrize("value", ["ERROR", "Error", "error"])
def test_string_enum_ignores_case(value):
    assert matches(context(MinerStatus.ERROR), "miner_state.status", "eq", value)
    assert matches(context(MinerStatus.ERROR), "miner_state.status", "in", [value, "off"])


def test_non_string_enum_compared_by_value():
    assert matches(context(), "level", "eq", 2)
    assert matches(context(), "level", "in", [1, 2])
    assert not matches(context(), "level", "eq", 1)


def test_value_ref_to_another_enum_field():
    ctx = context(MinerStatus.OFF)
    assert RuleEvaluator.evaluate_rule_conditions(
        ctx, {"field": "miner_state.status", "operator": "eq", "value_ref": "other_status"}
    )


def test_plain_strings_still_case_sensitive():
    ctx = SimpleNamespace(miner=SimpleNamespace(name="Antminer"))
    assert matches(ctx, "miner.name", "eq", "Antminer")
    assert not matches(ctx, "miner.name", "eq", "antminer")
