"""Tests for the decision on how to execute an action on a miner."""

from typing import Optional

import pytest

from edge_mining.domain.miner.common import MinerAction, MinerActionStep, MinerStatus, PowerStatus
from edge_mining.domain.miner.exceptions import MinerControllerConfigurationError
from edge_mining.domain.miner.services import plan_miner_action

START_MINING = MinerActionStep.START_MINING
STOP_MINING = MinerActionStep.STOP_MINING
POWER_ON = MinerActionStep.POWER_ON
POWER_OFF = MinerActionStep.POWER_OFF


def plan(
    action: MinerAction,
    mining: bool,
    power_ctrl: bool,
    power: Optional[PowerStatus],
    status: MinerStatus,
):
    return plan_miner_action(
        action, has_mining_control=mining, has_power_control=power_ctrl, power=power, status=status
    )


@pytest.mark.parametrize(
    "mining, power_ctrl, power, status, steps",
    [
        # Firmware and plug: plug off -> power on only, plug on -> firmware only, unknown -> firmware then plug.
        (True, True, PowerStatus.OFF, MinerStatus.OFF, (POWER_ON,)),
        (True, True, PowerStatus.ON, MinerStatus.PAUSED, (START_MINING,)),
        (True, True, PowerStatus.UNKNOWN, MinerStatus.UNKNOWN, (START_MINING, POWER_ON)),
        # Firmware only.
        (True, False, None, MinerStatus.PAUSED, (START_MINING,)),
        # Plug only: always through the plug.
        (False, True, PowerStatus.OFF, MinerStatus.OFF, (POWER_ON,)),
        (False, True, None, MinerStatus.UNKNOWN, (POWER_ON,)),
    ],
)
def test_start(mining, power_ctrl, power, status, steps):
    result = plan(MinerAction.START, mining, power_ctrl, power, status)
    assert result.steps == steps
    assert not result.is_noop


@pytest.mark.parametrize(
    "mining, power_ctrl, power, status, steps",
    [
        (True, True, PowerStatus.ON, MinerStatus.ON, (STOP_MINING,)),
        (True, False, None, MinerStatus.ON, (STOP_MINING,)),
        (False, True, PowerStatus.ON, MinerStatus.ON, (POWER_OFF,)),
        (True, True, PowerStatus.UNKNOWN, MinerStatus.UNKNOWN, (STOP_MINING,)),
    ],
)
def test_stop(mining, power_ctrl, power, status, steps):
    assert plan(MinerAction.STOP, mining, power_ctrl, power, status).steps == steps


@pytest.mark.parametrize(
    "action, power, status",
    [
        (MinerAction.START, PowerStatus.ON, MinerStatus.ON),
        (MinerAction.STOP, PowerStatus.OFF, MinerStatus.OFF),
        (MinerAction.STOP, PowerStatus.ON, MinerStatus.PAUSED),
        (MinerAction.PAUSE, PowerStatus.ON, MinerStatus.PAUSED),
        (MinerAction.PAUSE, PowerStatus.OFF, MinerStatus.OFF),
        (MinerAction.RESUME, PowerStatus.ON, MinerStatus.ON),
        (MinerAction.POWER_ON, PowerStatus.ON, MinerStatus.PAUSED),
        (MinerAction.POWER_OFF, PowerStatus.OFF, MinerStatus.OFF),
    ],
)
def test_already_in_requested_state(action, power, status):
    result = plan(action, True, True, power, status)
    assert result.is_noop
    assert result.skipped_reason


@pytest.mark.parametrize(
    "action, step",
    [
        (MinerAction.PAUSE, STOP_MINING),
        (MinerAction.RESUME, START_MINING),
    ],
)
def test_pause_and_resume(action, step):
    status = MinerStatus.ON if action == MinerAction.PAUSE else MinerStatus.PAUSED
    assert plan(action, True, True, PowerStatus.ON, status).steps == (step,)


@pytest.mark.parametrize(
    "action, step, power",
    [
        (MinerAction.POWER_ON, POWER_ON, PowerStatus.OFF),
        (MinerAction.POWER_OFF, POWER_OFF, PowerStatus.ON),
    ],
)
def test_power(action, step, power):
    assert plan(action, False, True, power, MinerStatus.UNKNOWN).steps == (step,)


@pytest.mark.parametrize(
    "action, mining, power_ctrl",
    [
        (MinerAction.START, False, False),
        (MinerAction.STOP, False, False),
        (MinerAction.PAUSE, False, True),
        (MinerAction.RESUME, False, True),
        (MinerAction.POWER_ON, True, False),
        (MinerAction.POWER_OFF, True, False),
    ],
)
def test_missing_controls(action, mining, power_ctrl):
    with pytest.raises(MinerControllerConfigurationError):
        plan(action, mining, power_ctrl, PowerStatus.UNKNOWN, MinerStatus.UNKNOWN)
