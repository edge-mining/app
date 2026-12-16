"""Domain services for the Mining Device Management domain of the Edge Mining application."""

from typing import List, Optional

from edge_mining.domain.miner.common import MinerAction, MinerActionStep, MinerStatus, PowerStatus
from edge_mining.domain.miner.exceptions import MinerControllerConfigurationError
from edge_mining.domain.miner.value_objects import MinerActionPlan


def plan_miner_action(
    action: MinerAction,
    has_mining_control: bool,
    has_power_control: bool,
    power: Optional[PowerStatus],
    status: MinerStatus,
) -> MinerActionPlan:
    """Decide how to execute an action on a miner.

    Args:
        action: The requested action.
        has_mining_control: Whether the miner firmware can start and stop mining.
        has_power_control: Whether the miner can be powered on and off (e.g. a smart plug).
        power: The power status, None when the miner has no power status feature.
        status: The overall status of the miner.

    Returns:
        The steps to try in order, or no steps when the miner is already in the
        requested state.

    Raises:
        MinerControllerConfigurationError: the miner lacks the controls the action needs.
    """
    if action == MinerAction.START:
        return _plan_start(has_mining_control, has_power_control, power, status)
    if action == MinerAction.STOP:
        return _plan_stop(has_mining_control, has_power_control, power, status)
    if action == MinerAction.PAUSE:
        _require(has_mining_control, "mining control", action)
        if status in (MinerStatus.PAUSED, MinerStatus.OFF) or power == PowerStatus.OFF:
            return MinerActionPlan(skipped_reason="mining is already stopped")
        return MinerActionPlan(steps=(MinerActionStep.STOP_MINING,))
    if action == MinerAction.RESUME:
        _require(has_mining_control, "mining control", action)
        if status == MinerStatus.ON:
            return MinerActionPlan(skipped_reason="the miner is already mining")
        return MinerActionPlan(steps=(MinerActionStep.START_MINING,))
    if action == MinerAction.POWER_ON:
        _require(has_power_control, "power control", action)
        if power == PowerStatus.ON:
            return MinerActionPlan(skipped_reason="the miner is already powered on")
        return MinerActionPlan(steps=(MinerActionStep.POWER_ON,))
    if action == MinerAction.POWER_OFF:
        _require(has_power_control, "power control", action)
        if power == PowerStatus.OFF:
            return MinerActionPlan(skipped_reason="the miner is already powered off")
        return MinerActionPlan(steps=(MinerActionStep.POWER_OFF,))
    raise ValueError(f"Unsupported miner action: {action}")


def _require(available: bool, control: str, action: MinerAction) -> None:
    if not available:
        action_name = action.value.replace("_", " ")
        raise MinerControllerConfigurationError(f"The miner has no {control}, required to {action_name}.")


def _plan_start(
    has_mining_control: bool,
    has_power_control: bool,
    power: Optional[PowerStatus],
    status: MinerStatus,
) -> MinerActionPlan:
    """Start mining: power the miner on first when the plug is off, otherwise resume through the firmware.

    When the firmware cannot start mining, powering the miner on is the fallback,
    unless the plug already reports it as powered.
    """
    if not has_mining_control and not has_power_control:
        raise MinerControllerConfigurationError("The miner has no mining control nor power control, required to start.")
    if status == MinerStatus.ON:
        return MinerActionPlan(skipped_reason="the miner is already mining")

    steps: List[MinerActionStep] = []
    # With the power off the firmware cannot answer: power on first.
    if has_mining_control and not (has_power_control and power == PowerStatus.OFF):
        steps.append(MinerActionStep.START_MINING)
    if has_power_control and (not has_mining_control or power != PowerStatus.ON):
        steps.append(MinerActionStep.POWER_ON)
    return MinerActionPlan(steps=tuple(steps))


def _plan_stop(
    has_mining_control: bool,
    has_power_control: bool,
    power: Optional[PowerStatus],
    status: MinerStatus,
) -> MinerActionPlan:
    """Stop mining: pause through the firmware when possible, leaving the miner powered, otherwise power it off."""
    if not has_mining_control and not has_power_control:
        raise MinerControllerConfigurationError("The miner has no mining control nor power control, required to stop.")
    if power == PowerStatus.OFF:
        return MinerActionPlan(skipped_reason="the miner is already powered off")
    if status in (MinerStatus.OFF, MinerStatus.PAUSED):
        return MinerActionPlan(skipped_reason="the miner is not mining")

    if has_mining_control:
        return MinerActionPlan(steps=(MinerActionStep.STOP_MINING,))
    return MinerActionPlan(steps=(MinerActionStep.POWER_OFF,))
