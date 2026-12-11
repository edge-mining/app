"""Reading of the miner status from its power and mining status features.

A miner can have a controller telling whether it is powered (for example a
smart plug) and one telling whether its firmware is hashing. ``read_miner_status``
reads both, when configured, and derives the overall ``MinerStatus``.
"""

from dataclasses import dataclass
from typing import Optional

from edge_mining.application.interfaces import AdapterServiceInterface
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import (
    MinerFeatureType,
    MinerStatus,
    MiningStatus,
    PowerStatus,
    derive_miner_status,
)
from edge_mining.domain.miner.ports import MiningStatusMonitorPort, PowerStatusMonitorPort
from edge_mining.shared.logging.port import LoggerPort


@dataclass(frozen=True)
class MinerStatusReading:
    """The power status, mining status and overall status of a miner.

    ``power`` and ``mining`` are None when the miner has no controller
    providing that status.
    """

    power: Optional[PowerStatus]
    mining: Optional[MiningStatus]
    status: MinerStatus

    @property
    def available(self) -> bool:
        """Whether at least one status feature is configured for the miner."""
        return self.power is not None or self.mining is not None

    @property
    def power_status(self) -> PowerStatus:
        """The power status, UNKNOWN when not configured."""
        return self.power or PowerStatus.UNKNOWN

    @property
    def mining_status(self) -> MiningStatus:
        """The mining status, UNKNOWN when not configured."""
        return self.mining or MiningStatus.UNKNOWN


async def read_miner_status(
    adapter_service: AdapterServiceInterface,
    miner: Miner,
    logger: Optional[LoggerPort] = None,
) -> MinerStatusReading:
    """Read the power and mining status of a miner and derive its overall status.

    A controller that raises an error counts as an unknown answer, so that,
    for example, a firmware unreachable because the plug is off does not hide
    the power status.
    """
    power: Optional[PowerStatus] = None
    mining: Optional[MiningStatus] = None

    power_port = await adapter_service.get_miner_feature_port(miner, MinerFeatureType.POWER_STATUS_MONITORING)
    if isinstance(power_port, PowerStatusMonitorPort):
        try:
            power = await power_port.get_power_status()
        except Exception as e:  # pylint: disable=broad-exception-caught
            if logger:
                logger.warning(f"Failed to read the power status of miner {miner.name}: {e}")
            power = PowerStatus.UNKNOWN

    mining_port = await adapter_service.get_miner_feature_port(miner, MinerFeatureType.MINING_STATUS_MONITORING)
    if isinstance(mining_port, MiningStatusMonitorPort):
        if power == PowerStatus.OFF:
            # No power, the firmware cannot answer: skip the call.
            mining = MiningStatus.UNKNOWN
        else:
            try:
                mining = await mining_port.get_mining_status()
            except Exception as e:  # pylint: disable=broad-exception-caught
                if logger:
                    logger.warning(f"Failed to read the mining status of miner {miner.name}: {e}")
                mining = MiningStatus.UNKNOWN

    return MinerStatusReading(power=power, mining=mining, status=derive_miner_status(power, mining))
