"""Collection of Common Objects for the Automation domain of the Edge Mining application."""

from enum import Enum

# The longest a miner can be held by the steps run before an action, in seconds.
MAX_BEFORE_ACTION_SECONDS = 600.0


class HookPhase(Enum):
    """When a hook runs, relative to the action on the miner."""

    BEFORE = "before"  # Before the commands to the miner, while the miner is reserved for the action
    AFTER = "after"  # Once the action has succeeded


class HookOriginFilter(Enum):
    """Which origins of the action a hook reacts to."""

    ANY = "any"
    MANUAL = "manual"
    AUTOMATIC = "automatic"  # Decided by an optimization unit


class HookStepType(Enum):
    """Types of step a hook can run."""

    FEATURE_COMMAND = "feature_command"  # A command on a miner feature (e.g. the external fan)
    NOTIFY = "notify"  # A message through a notifier
    WAIT = "wait"  # A fixed pause
    WAIT_UNTIL = "wait_until"  # Wait until a feature reading meets a threshold


class FailurePolicy(Enum):
    """What happens when a step fails."""

    CONTINUE = "continue"  # Go on with the next step
    ABORT_ACTION = "abort_action"  # Stop the hook and cancel the action (steps run before the action only)


class FeatureCommand(Enum):
    """Commands on a miner feature."""

    EXTERNAL_FAN_ON = "external_fan_on"
    EXTERNAL_FAN_OFF = "external_fan_off"
    EXTERNAL_FAN_SPEED = "external_fan_speed"


class HookReading(Enum):
    """Feature readings a step can wait on."""

    INLET_TEMPERATURE = "inlet_temperature"
    OUTLET_TEMPERATURE = "outlet_temperature"
    EXTERNAL_FAN_SPEED = "external_fan_speed"
    POWER = "power"


class ComparisonOperator(Enum):
    """Comparison between a reading and a threshold."""

    LT = "lt"
    LTE = "lte"
    GT = "gt"
    GTE = "gte"

    def compare(self, value: float, threshold: float) -> bool:
        """Whether the value meets the threshold."""
        if self == ComparisonOperator.LT:
            return value < threshold
        if self == ComparisonOperator.LTE:
            return value <= threshold
        if self == ComparisonOperator.GT:
            return value > threshold
        return value >= threshold


class StepOutcomeStatus(Enum):
    """The outcome of a step."""

    DONE = "done"
    SKIPPED = "skipped"
    FAILED = "failed"
