"""Tests for the overall miner status derived from power and mining status."""

import pytest

from edge_mining.domain.miner.common import MinerStatus, MiningStatus, PowerStatus, derive_miner_status


@pytest.mark.parametrize(
    "power, mining, expected",
    [
        # Power off wins: the firmware cannot answer without power.
        (PowerStatus.OFF, None, MinerStatus.OFF),
        (PowerStatus.OFF, MiningStatus.UNKNOWN, MinerStatus.OFF),
        (PowerStatus.OFF, MiningStatus.MINING, MinerStatus.OFF),
        (PowerStatus.OFF, MiningStatus.PAUSED, MinerStatus.OFF),
        # The firmware tells whether the miner is hashing.
        (PowerStatus.ON, MiningStatus.MINING, MinerStatus.ON),
        (None, MiningStatus.MINING, MinerStatus.ON),
        (PowerStatus.UNKNOWN, MiningStatus.MINING, MinerStatus.ON),
        (PowerStatus.ON, MiningStatus.PAUSED, MinerStatus.PAUSED),
        (None, MiningStatus.PAUSED, MinerStatus.PAUSED),
        (PowerStatus.UNKNOWN, MiningStatus.PAUSED, MinerStatus.PAUSED),
        # Only a plug: powered means running.
        (PowerStatus.ON, None, MinerStatus.ON),
        # Powered but the firmware does not answer (booting or unreachable).
        (PowerStatus.ON, MiningStatus.UNKNOWN, MinerStatus.UNKNOWN),
        # Nothing known.
        (None, None, MinerStatus.UNKNOWN),
        (PowerStatus.UNKNOWN, None, MinerStatus.UNKNOWN),
        (None, MiningStatus.UNKNOWN, MinerStatus.UNKNOWN),
        (PowerStatus.UNKNOWN, MiningStatus.UNKNOWN, MinerStatus.UNKNOWN),
    ],
)
def test_derive_miner_status(power, mining, expected):
    assert derive_miner_status(power, mining) == expected
