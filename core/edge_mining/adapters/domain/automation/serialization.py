"""Conversion of hook definitions to and from plain data, for storage."""

import uuid
from typing import Any, Dict, Optional

from edge_mining.domain.automation.common import (
    ComparisonOperator,
    FailurePolicy,
    FeatureCommand,
    HookOriginFilter,
    HookPhase,
    HookReading,
    HookStepType,
)
from edge_mining.domain.automation.value_objects import HookStep, HookTrigger
from edge_mining.domain.common import EntityId
from edge_mining.domain.miner.common import MinerAction


def _id(value: Optional[str]) -> Optional[EntityId]:
    return EntityId(uuid.UUID(value)) if value else None


def _str(value: Optional[Any]) -> Optional[str]:
    return str(value) if value is not None else None


def trigger_to_dict(trigger: HookTrigger) -> Dict[str, Any]:
    """Plain data of a trigger."""
    return {
        "actions": [a.value for a in trigger.actions],
        "phase": trigger.phase.value,
        "origin": trigger.origin.value,
        "optimization_unit_id": _str(trigger.optimization_unit_id),
        "policy_id": _str(trigger.policy_id),
    }


def trigger_from_dict(data: Dict[str, Any]) -> HookTrigger:
    """A trigger from its plain data."""
    return HookTrigger(
        actions=tuple(MinerAction(a) for a in data.get("actions", [])),
        phase=HookPhase(data.get("phase", HookPhase.AFTER.value)),
        origin=HookOriginFilter(data.get("origin", HookOriginFilter.ANY.value)),
        optimization_unit_id=_id(data.get("optimization_unit_id")),
        policy_id=_id(data.get("policy_id")),
    )


def step_to_dict(step: HookStep) -> Dict[str, Any]:
    """Plain data of a step."""
    return {
        "type": step.type.value,
        "delay_seconds": step.delay_seconds,
        "on_failure": step.on_failure.value,
        "command": step.command.value if step.command else None,
        "speed_percent": step.speed_percent,
        "skip_if_shared_in_use": step.skip_if_shared_in_use,
        "notifier_id": _str(step.notifier_id),
        "message": step.message,
        "wait_seconds": step.wait_seconds,
        "reading": step.reading.value if step.reading else None,
        "operator": step.operator.value if step.operator else None,
        "threshold": step.threshold,
        "timeout_seconds": step.timeout_seconds,
        "poll_interval_seconds": step.poll_interval_seconds,
    }


def step_from_dict(data: Dict[str, Any]) -> HookStep:
    """A step from its plain data."""
    return HookStep(
        type=HookStepType(data["type"]),
        delay_seconds=float(data.get("delay_seconds") or 0.0),
        on_failure=FailurePolicy(data.get("on_failure", FailurePolicy.CONTINUE.value)),
        command=FeatureCommand(data["command"]) if data.get("command") else None,
        speed_percent=data.get("speed_percent"),
        skip_if_shared_in_use=bool(data.get("skip_if_shared_in_use", False)),
        notifier_id=_id(data.get("notifier_id")),
        message=data.get("message"),
        wait_seconds=data.get("wait_seconds"),
        reading=HookReading(data["reading"]) if data.get("reading") else None,
        operator=ComparisonOperator(data["operator"]) if data.get("operator") else None,
        threshold=data.get("threshold"),
        timeout_seconds=data.get("timeout_seconds"),
        poll_interval_seconds=float(data.get("poll_interval_seconds") or 10.0),
    )
