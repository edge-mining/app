"""API schemas of the Automation domain."""

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from edge_mining.domain.automation.aggregate_roots import MinerActionHook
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
from edge_mining.domain.automation.value_objects import HookExecutionReport, HookRun, HookStep, HookTrigger
from edge_mining.domain.common import EntityId
from edge_mining.domain.miner.common import ActionOriginType, MinerAction


def _entity_id(value: Optional[uuid.UUID]) -> Optional[EntityId]:
    return EntityId(value) if value else None


class HookTriggerSchema(BaseModel):
    """When a hook runs."""

    actions: List[MinerAction] = Field(..., description="Miner actions the hook reacts to")
    phase: HookPhase = Field(default=HookPhase.AFTER, description="Before or after the action")
    origin: HookOriginFilter = Field(default=HookOriginFilter.ANY, description="Origins of the action")
    optimization_unit_id: Optional[uuid.UUID] = Field(
        default=None, description="Only actions decided by this optimization unit (automatic origin)"
    )
    policy_id: Optional[uuid.UUID] = Field(
        default=None, description="Only actions decided with this policy (automatic origin)"
    )

    @classmethod
    def from_model(cls, trigger: HookTrigger) -> "HookTriggerSchema":
        """Schema of a trigger."""
        return cls(
            actions=list(trigger.actions),
            phase=trigger.phase,
            origin=trigger.origin,
            optimization_unit_id=trigger.optimization_unit_id,
            policy_id=trigger.policy_id,
        )

    def to_model(self) -> HookTrigger:
        """Trigger of the schema."""
        return HookTrigger(
            actions=tuple(self.actions),
            phase=self.phase,
            origin=self.origin,
            optimization_unit_id=_entity_id(self.optimization_unit_id),
            policy_id=_entity_id(self.policy_id),
        )


class HookStepSchema(BaseModel):
    """A step of a hook: only the fields of its type are used."""

    type: HookStepType
    delay_seconds: float = Field(default=0.0, ge=0, description="Wait before running the step")
    on_failure: FailurePolicy = FailurePolicy.CONTINUE

    command: Optional[FeatureCommand] = None
    speed_percent: Optional[float] = Field(default=None, ge=0, le=100)
    skip_if_shared_in_use: bool = Field(default=False, description="Do not turn off a fan another running miner uses")

    notifier_id: Optional[uuid.UUID] = None
    message: Optional[str] = Field(default=None, description="{miner} and {action} are replaced")

    wait_seconds: Optional[float] = Field(default=None, gt=0)

    reading: Optional[HookReading] = None
    operator: Optional[ComparisonOperator] = None
    threshold: Optional[float] = None
    timeout_seconds: Optional[float] = Field(default=None, gt=0)
    poll_interval_seconds: float = Field(default=10.0, ge=1)

    @classmethod
    def from_model(cls, step: HookStep) -> "HookStepSchema":
        """Schema of a step."""
        return cls(
            type=step.type,
            delay_seconds=step.delay_seconds,
            on_failure=step.on_failure,
            command=step.command,
            speed_percent=step.speed_percent,
            skip_if_shared_in_use=step.skip_if_shared_in_use,
            notifier_id=step.notifier_id,
            message=step.message,
            wait_seconds=step.wait_seconds,
            reading=step.reading,
            operator=step.operator,
            threshold=step.threshold,
            timeout_seconds=step.timeout_seconds,
            poll_interval_seconds=step.poll_interval_seconds,
        )

    def to_model(self) -> HookStep:
        """Step of the schema."""
        return HookStep(
            type=self.type,
            delay_seconds=self.delay_seconds,
            on_failure=self.on_failure,
            command=self.command,
            speed_percent=self.speed_percent,
            skip_if_shared_in_use=self.skip_if_shared_in_use,
            notifier_id=_entity_id(self.notifier_id),
            message=self.message,
            wait_seconds=self.wait_seconds,
            reading=self.reading,
            operator=self.operator,
            threshold=self.threshold,
            timeout_seconds=self.timeout_seconds,
            poll_interval_seconds=self.poll_interval_seconds,
        )


class MinerActionHookCreateSchema(BaseModel):
    """Definition of a hook, to create or update it."""

    name: str = Field(..., min_length=1)
    enabled: bool = True
    trigger: HookTriggerSchema
    steps: List[HookStepSchema] = Field(..., min_length=1)


class MinerActionHookSchema(MinerActionHookCreateSchema):
    """A hook of a miner."""

    id: uuid.UUID
    miner_id: uuid.UUID
    last_run: Optional["HookRunSchema"] = Field(default=None, description="The last time the hook ran")

    @classmethod
    def from_model(cls, hook: MinerActionHook) -> "MinerActionHookSchema":
        """Schema of a hook."""
        return cls(
            id=hook.id,
            miner_id=hook.miner_id,
            name=hook.name,
            enabled=hook.enabled,
            trigger=HookTriggerSchema.from_model(hook.trigger),
            steps=[HookStepSchema.from_model(s) for s in hook.steps],
            last_run=HookRunSchema.from_model(hook.last_run) if hook.last_run else None,
        )


class HookStepOutcomeSchema(BaseModel):
    """What happened to a step."""

    index: int
    type: HookStepType
    status: StepOutcomeStatus
    message: str


class HookExecutionReportSchema(BaseModel):
    """What happened when a hook ran."""

    hook_id: uuid.UUID
    hook_name: str
    phase: HookPhase
    outcomes: List[HookStepOutcomeSchema]
    aborted: bool
    abort_reason: Optional[str]
    cancelled: bool
    dry_run: bool
    success: bool

    @classmethod
    def from_model(cls, report: HookExecutionReport) -> "HookExecutionReportSchema":
        """Schema of a report."""
        return cls(
            hook_id=report.hook_id,
            hook_name=report.hook_name,
            phase=report.phase,
            outcomes=[
                HookStepOutcomeSchema(index=o.index, type=o.type, status=o.status, message=o.message)
                for o in report.outcomes
            ],
            aborted=report.aborted,
            abort_reason=report.abort_reason,
            cancelled=report.cancelled,
            dry_run=report.dry_run,
            success=report.success,
        )


class HookRunSchema(BaseModel):
    """The last time a hook ran around an action."""

    ran_at: datetime
    action: MinerAction
    origin_type: ActionOriginType
    report: HookExecutionReportSchema

    @classmethod
    def from_model(cls, run: HookRun) -> "HookRunSchema":
        """Schema of a run."""
        return cls(
            ran_at=run.ran_at,
            action=run.action,
            origin_type=run.origin_type,
            report=HookExecutionReportSchema.from_model(run.report),
        )


MinerActionHookSchema.model_rebuild()
