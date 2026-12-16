"""Tests for the miner action hook aggregate: trigger matching and validation."""

import uuid

from edge_mining.domain.automation.aggregate_roots import MinerActionHook
from edge_mining.domain.automation.common import (
    MAX_BEFORE_ACTION_SECONDS,
    ComparisonOperator,
    FailurePolicy,
    FeatureCommand,
    HookOriginFilter,
    HookPhase,
    HookReading,
    HookStepType,
)
from edge_mining.domain.automation.value_objects import HookStep, HookTrigger
from edge_mining.domain.miner.common import MinerAction
from edge_mining.domain.miner.value_objects import ActionOrigin

UNIT = uuid.uuid4()
POLICY = uuid.uuid4()
FAN_ON = HookStep(type=HookStepType.FEATURE_COMMAND, command=FeatureCommand.EXTERNAL_FAN_ON)


def automatic(unit=UNIT, policy=POLICY) -> ActionOrigin:
    return ActionOrigin.optimization(unit, "Solar", policy, "Surplus")


def hook(trigger: HookTrigger, *steps: HookStep, enabled: bool = True) -> MinerActionHook:
    return MinerActionHook(name="Fan", enabled=enabled, trigger=trigger, steps=list(steps) or [FAN_ON])


class TestTriggerMatching:
    def test_matches_action_and_phase(self):
        trigger = HookTrigger(actions=(MinerAction.START,), phase=HookPhase.BEFORE)
        assert trigger.matches(MinerAction.START, HookPhase.BEFORE, ActionOrigin.manual())
        assert not trigger.matches(MinerAction.STOP, HookPhase.BEFORE, ActionOrigin.manual())
        assert not trigger.matches(MinerAction.START, HookPhase.AFTER, ActionOrigin.manual())

    def test_any_origin(self):
        trigger = HookTrigger(actions=(MinerAction.STOP,))
        assert trigger.matches(MinerAction.STOP, HookPhase.AFTER, ActionOrigin.manual())
        assert trigger.matches(MinerAction.STOP, HookPhase.AFTER, automatic())

    def test_manual_origin_only(self):
        trigger = HookTrigger(actions=(MinerAction.STOP,), origin=HookOriginFilter.MANUAL)
        assert trigger.matches(MinerAction.STOP, HookPhase.AFTER, ActionOrigin.manual())
        assert not trigger.matches(MinerAction.STOP, HookPhase.AFTER, automatic())

    def test_automatic_origin_only(self):
        trigger = HookTrigger(actions=(MinerAction.STOP,), origin=HookOriginFilter.AUTOMATIC)
        assert not trigger.matches(MinerAction.STOP, HookPhase.AFTER, ActionOrigin.manual())
        assert trigger.matches(MinerAction.STOP, HookPhase.AFTER, automatic())

    def test_automatic_origin_restricted_to_unit_and_policy(self):
        trigger = HookTrigger(
            actions=(MinerAction.STOP,), origin=HookOriginFilter.AUTOMATIC, optimization_unit_id=UNIT, policy_id=POLICY
        )
        assert trigger.matches(MinerAction.STOP, HookPhase.AFTER, automatic())
        assert not trigger.matches(MinerAction.STOP, HookPhase.AFTER, automatic(unit=uuid.uuid4()))
        assert not trigger.matches(MinerAction.STOP, HookPhase.AFTER, automatic(policy=uuid.uuid4()))

    def test_disabled_hook_never_applies(self):
        trigger = HookTrigger(actions=(MinerAction.START,))
        assert hook(trigger).applies_to(MinerAction.START, HookPhase.AFTER, ActionOrigin.manual())
        assert not hook(trigger, enabled=False).applies_to(MinerAction.START, HookPhase.AFTER, ActionOrigin.manual())


class TestValidation:
    def test_valid_hook(self):
        assert hook(HookTrigger(actions=(MinerAction.START,), phase=HookPhase.BEFORE)).validate() == []

    def test_needs_name_action_and_step(self):
        errors = MinerActionHook(name=" ", trigger=HookTrigger(), steps=[]).validate()
        assert any("name" in e for e in errors)
        assert any("at least one action" in e for e in errors)
        assert any("at least one step" in e for e in errors)

    def test_unit_restriction_needs_automatic_origin(self):
        trigger = HookTrigger(actions=(MinerAction.START,), optimization_unit_id=UNIT)
        assert any("automatic origin" in e for e in hook(trigger).validate())

    def test_abort_only_before_the_action(self):
        step = HookStep(
            type=HookStepType.FEATURE_COMMAND,
            command=FeatureCommand.EXTERNAL_FAN_OFF,
            on_failure=FailurePolicy.ABORT_ACTION,
        )
        after = hook(HookTrigger(actions=(MinerAction.STOP,), phase=HookPhase.AFTER), step)
        before = hook(HookTrigger(actions=(MinerAction.STOP,), phase=HookPhase.BEFORE), step)
        assert any("abort" in e for e in after.validate())
        assert before.validate() == []

    def test_before_steps_capped(self):
        wait = HookStep(type=HookStepType.WAIT, wait_seconds=MAX_BEFORE_ACTION_SECONDS)
        before = hook(HookTrigger(actions=(MinerAction.START,), phase=HookPhase.BEFORE), FAN_ON, wait)
        assert before.validate() == []
        longer = hook(
            HookTrigger(actions=(MinerAction.START,), phase=HookPhase.BEFORE),
            HookStep(type=HookStepType.FEATURE_COMMAND, command=FeatureCommand.EXTERNAL_FAN_ON, delay_seconds=1),
            wait,
        )
        assert any("limit" in e for e in longer.validate())
        after = hook(HookTrigger(actions=(MinerAction.STOP,), phase=HookPhase.AFTER), wait, wait)
        assert after.validate() == []

    def test_step_fields_by_type(self):
        assert HookStep(type=HookStepType.FEATURE_COMMAND).validate()
        assert HookStep(type=HookStepType.FEATURE_COMMAND, command=FeatureCommand.EXTERNAL_FAN_SPEED).validate()
        assert (
            HookStep(
                type=HookStepType.FEATURE_COMMAND, command=FeatureCommand.EXTERNAL_FAN_SPEED, speed_percent=60
            ).validate()
            == []
        )
        assert HookStep(
            type=HookStepType.FEATURE_COMMAND, command=FeatureCommand.EXTERNAL_FAN_ON, skip_if_shared_in_use=True
        ).validate()
        assert HookStep(type=HookStepType.NOTIFY, notifier_id=uuid.uuid4()).validate()
        assert HookStep(type=HookStepType.WAIT).validate()
        assert HookStep(type=HookStepType.WAIT_UNTIL, reading=HookReading.OUTLET_TEMPERATURE).validate()
        assert (
            HookStep(
                type=HookStepType.WAIT_UNTIL,
                reading=HookReading.OUTLET_TEMPERATURE,
                operator=ComparisonOperator.LT,
                threshold=40,
                timeout_seconds=300,
            ).validate()
            == []
        )
        assert HookStep(type=HookStepType.WAIT, wait_seconds=5, delay_seconds=-1).validate()
