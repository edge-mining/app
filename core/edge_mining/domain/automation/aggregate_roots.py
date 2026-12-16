"""Collection of Aggregate Roots for the Automation domain of the Edge Mining application."""

import uuid
from dataclasses import dataclass, field
from typing import List, Optional

from edge_mining.domain.automation.common import MAX_BEFORE_ACTION_SECONDS, FailurePolicy, HookPhase
from edge_mining.domain.automation.value_objects import HookRun, HookStep, HookTrigger
from edge_mining.domain.common import AggregateRoot, EntityId
from edge_mining.domain.miner.common import MinerAction
from edge_mining.domain.miner.value_objects import ActionOrigin


@dataclass
class MinerActionHook(AggregateRoot):
    """Steps run before or after the actions on one miner.

    The hook refers to its miner by id: the miner domain does not know about hooks.
    """

    miner_id: EntityId = field(default_factory=lambda: EntityId(uuid.uuid4()))
    name: str = ""
    enabled: bool = True
    trigger: HookTrigger = field(default_factory=HookTrigger)
    steps: List[HookStep] = field(default_factory=list)
    last_run: Optional[HookRun] = None  # Dry runs are not recorded

    def applies_to(self, action: MinerAction, phase: HookPhase, origin: ActionOrigin) -> bool:
        """Whether the hook runs for this action, in this phase, requested from this origin."""
        return self.enabled and self.trigger.matches(action, phase, origin)

    @property
    def max_duration_seconds(self) -> float:
        """The longest the hook can take."""
        return sum(step.max_duration_seconds for step in self.steps)

    def validate(self) -> List[str]:
        """The problems of the hook, empty when valid."""
        errors: List[str] = []
        if not self.name.strip():
            errors.append("The hook needs a name.")
        errors.extend(self.trigger.validate())
        if not self.steps:
            errors.append("The hook needs at least one step.")
        for index, step in enumerate(self.steps, start=1):
            errors.extend(f"Step {index}: {error}" for error in step.validate())
            if step.on_failure == FailurePolicy.ABORT_ACTION and self.trigger.phase != HookPhase.BEFORE:
                errors.append(f"Step {index}: only a step run before the action can abort it.")
        if self.trigger.phase == HookPhase.BEFORE and self.max_duration_seconds > MAX_BEFORE_ACTION_SECONDS:
            errors.append(
                f"The steps run before the action can take up to {self.max_duration_seconds:.0f} seconds, "
                f"more than the limit of {MAX_BEFORE_ACTION_SECONDS:.0f}."
            )
        return errors
