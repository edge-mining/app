"""Collection of Value Objects for the Automation domain of the Edge Mining application."""

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Tuple

from edge_mining.domain.automation.common import (
    ComparisonOperator,
    FailurePolicy,
    FeatureCommand,
    HookOriginFilter,
    HookPhase,
    HookReading,
    HookStepType,
    StepOutcomeStatus,
)
from edge_mining.domain.common import EntityId, ValueObject
from edge_mining.domain.miner.common import ActionOriginType, MinerAction
from edge_mining.domain.miner.value_objects import ActionOrigin


@dataclass(frozen=True)
class HookTrigger(ValueObject):
    """When a hook runs: the actions it reacts to, the phase and the origins of the action.

    An automatic origin can be restricted to one optimization unit and/or one policy.
    """

    actions: Tuple[MinerAction, ...] = ()
    phase: HookPhase = HookPhase.AFTER
    origin: HookOriginFilter = HookOriginFilter.ANY
    optimization_unit_id: Optional[EntityId] = None
    policy_id: Optional[EntityId] = None

    def matches(self, action: MinerAction, phase: HookPhase, origin: ActionOrigin) -> bool:
        """Whether the hook runs for this action, in this phase, requested from this origin."""
        if phase != self.phase or action not in self.actions:
            return False
        if self.origin == HookOriginFilter.MANUAL:
            return origin.type == ActionOriginType.MANUAL
        if self.origin == HookOriginFilter.AUTOMATIC:
            if origin.type != ActionOriginType.OPTIMIZATION:
                return False
            if self.optimization_unit_id is not None and origin.optimization_unit_id != self.optimization_unit_id:
                return False
            if self.policy_id is not None and origin.policy_id != self.policy_id:
                return False
        return True

    def validate(self) -> List[str]:
        """The problems of the trigger, empty when valid."""
        errors: List[str] = []
        if not self.actions:
            errors.append("The trigger needs at least one action.")
        if len(set(self.actions)) != len(self.actions):
            errors.append("The trigger lists an action more than once.")
        if self.origin != HookOriginFilter.AUTOMATIC and (self.optimization_unit_id or self.policy_id):
            errors.append("An optimization unit or a policy can only restrict an automatic origin.")
        return errors


@dataclass(frozen=True)
class HookStep(ValueObject):
    """A step of a hook.

    Only the fields of its type are used:
    - feature command: ``command``, ``speed_percent`` (speed only), ``skip_if_shared_in_use`` (fan off only);
    - notify: ``notifier_id``, ``message`` (``{miner}`` and ``{action}`` are replaced);
    - wait: ``wait_seconds``;
    - wait until: ``reading``, ``operator``, ``threshold``, ``timeout_seconds``, ``poll_interval_seconds``.
      The threshold is in the unit of the reading as reported by its controller.
    """

    type: HookStepType
    delay_seconds: float = 0.0  # Wait before running the step
    on_failure: FailurePolicy = FailurePolicy.CONTINUE

    command: Optional[FeatureCommand] = None
    speed_percent: Optional[float] = None
    skip_if_shared_in_use: bool = False

    notifier_id: Optional[EntityId] = None
    message: Optional[str] = None

    wait_seconds: Optional[float] = None

    reading: Optional[HookReading] = None
    operator: Optional[ComparisonOperator] = None
    threshold: Optional[float] = None
    timeout_seconds: Optional[float] = None
    poll_interval_seconds: float = 10.0

    @property
    def max_duration_seconds(self) -> float:
        """The longest the step can take, including its delay."""
        duration = self.delay_seconds
        if self.type == HookStepType.WAIT:
            duration += self.wait_seconds or 0.0
        elif self.type == HookStepType.WAIT_UNTIL:
            duration += self.timeout_seconds or 0.0
        return duration

    def validate(self) -> List[str]:
        """The problems of the step, empty when valid."""
        errors: List[str] = []
        if self.delay_seconds < 0:
            errors.append("The delay cannot be negative.")

        if self.type == HookStepType.FEATURE_COMMAND:
            if self.command is None:
                errors.append("A feature command step needs a command.")
            if self.command == FeatureCommand.EXTERNAL_FAN_SPEED and (
                self.speed_percent is None or not 0 <= self.speed_percent <= 100
            ):
                errors.append("A fan speed command needs a speed between 0 and 100.")
            if self.skip_if_shared_in_use and self.command != FeatureCommand.EXTERNAL_FAN_OFF:
                errors.append("Skipping a shared fan applies only when turning the fan off.")
        elif self.type == HookStepType.NOTIFY:
            if self.notifier_id is None:
                errors.append("A notify step needs a notifier.")
            if not (self.message or "").strip():
                errors.append("A notify step needs a message.")
        elif self.type == HookStepType.WAIT:
            if self.wait_seconds is None or self.wait_seconds <= 0:
                errors.append("A wait step needs a positive duration.")
        elif self.type == HookStepType.WAIT_UNTIL:
            if self.reading is None or self.operator is None or self.threshold is None:
                errors.append("A wait until step needs a reading, an operator and a threshold.")
            if self.timeout_seconds is None or self.timeout_seconds <= 0:
                errors.append("A wait until step needs a positive timeout.")
            if self.poll_interval_seconds < 1:
                errors.append("A wait until step cannot poll more than once a second.")
        return errors


@dataclass(frozen=True)
class HookStepOutcome(ValueObject):
    """What happened to a step."""

    index: int
    type: HookStepType
    status: StepOutcomeStatus
    message: str = ""


@dataclass(frozen=True)
class HookExecutionReport(ValueObject):
    """What happened when a hook ran."""

    hook_id: EntityId
    hook_name: str
    phase: HookPhase
    outcomes: Tuple[HookStepOutcome, ...] = ()
    aborted: bool = False  # A failing step with the abort policy stopped the hook
    abort_reason: Optional[str] = None
    cancelled: bool = False  # A new action on the miner cancelled the remaining steps
    dry_run: bool = False

    @property
    def success(self) -> bool:
        """Whether every step was done or skipped."""
        return (
            not self.aborted and not self.cancelled and all(o.status != StepOutcomeStatus.FAILED for o in self.outcomes)
        )


@dataclass(frozen=True)
class HookRun(ValueObject):
    """The last time a hook ran around an action: when, for which action and with which outcome."""

    ran_at: datetime
    action: MinerAction
    origin_type: ActionOriginType
    report: HookExecutionReport
