"""Collection of Common Objects for the Mining Device Management domain of the Edge Mining application."""

from enum import Enum
from typing import Optional

from edge_mining.domain.common import AdapterType


class MinerStatus(Enum):
    """Enum for the different miner statuses."""

    UNKNOWN = "unknown"
    OFF = "off"
    ON = "on"
    STARTING = "starting"
    STOPPING = "stopping"
    PAUSED = "paused"
    ERROR = "error"


class PowerStatus(Enum):
    """Whether the miner is powered, as reported for example by a smart plug."""

    UNKNOWN = "unknown"
    OFF = "off"
    ON = "on"


class MiningStatus(Enum):
    """Whether the miner firmware is hashing, as reported by the miner itself."""

    UNKNOWN = "unknown"
    PAUSED = "paused"
    MINING = "mining"


def derive_miner_status(power: Optional[PowerStatus], mining: Optional[MiningStatus]) -> MinerStatus:
    """The overall miner status from its power status and its mining status.

    None means the miner has no controller providing that status.

    - Power off: the miner is off, whatever the firmware says (it cannot answer).
    - Firmware mining or paused: on or paused.
    - Power on and no firmware status configured: on, the only information available.
    - Anything else: unknown (for example power on while the firmware is booting).
    """
    if power == PowerStatus.OFF:
        return MinerStatus.OFF
    if mining == MiningStatus.MINING:
        return MinerStatus.ON
    if mining == MiningStatus.PAUSED:
        return MinerStatus.PAUSED
    if power == PowerStatus.ON and mining is None:
        return MinerStatus.ON
    return MinerStatus.UNKNOWN


class MinerFeatureType(Enum):
    """Types of features that a miner can support, provided by controllers."""

    # Monitoring (read-only)
    HASHRATE_MONITORING = "hashrate_monitoring"
    POWER_MONITORING = "power_monitoring"
    POWER_STATUS_MONITORING = "power_status_monitoring"
    MINING_STATUS_MONITORING = "mining_status_monitoring"
    HASHBOARD_MONITORING = "hashboard_monitoring"
    INLET_TEMPERATURE_MONITORING = "inlet_temperature_monitoring"
    OUTLET_TEMPERATURE_MONITORING = "outlet_temperature_monitoring"
    FAN_SPEED_INTERNAL_MONITORING = "fan_speed_internal_monitoring"
    FAN_SPEED_EXTERNAL_MONITORING = "fan_speed_external_monitoring"
    OPERATIONAL_MONITORING = "operational_monitoring"

    # Control (write)
    MINING_CONTROL = "mining_control"
    POWER_CONTROL = "power_control"
    INTERNAL_FAN_CONTROL = "internal_fan_control"
    EXTERNAL_FAN_CONTROL = "external_fan_control"

    # Info
    MAX_POWER_DETECTION = "max_power_detection"
    MAX_HASHRATE_DETECTION = "max_hashrate_detection"
    DEVICE_INFO_DETECTION = "device_info_detection"


class MinerAction(Enum):
    """Actions that can be requested on a miner."""

    START = "start"  # Mining, powering the miner on first when needed
    STOP = "stop"  # Not mining, through the firmware when possible, otherwise powered off
    PAUSE = "pause"  # Pause mining through the firmware, leaving the miner powered
    RESUME = "resume"  # Resume mining through the firmware
    POWER_ON = "power_on"  # Power the miner on (e.g. its smart plug)
    POWER_OFF = "power_off"  # Power the miner off (e.g. its smart plug)


class MinerActionStep(Enum):
    """A command sent to the controllers of a miner while executing an action."""

    START_MINING = "start_mining"
    STOP_MINING = "stop_mining"
    POWER_ON = "power_on"
    POWER_OFF = "power_off"


class ActionOriginType(Enum):
    """Who requested an action on a miner."""

    MANUAL = "manual"  # A user, from the API or the CLI
    OPTIMIZATION = "optimization"  # The policy of an optimization unit


class MinerControllerAdapter(AdapterType):
    """Types of miner controller adapter."""

    DUMMY = "dummy"
    HOME_ASSISTANT_API = "home_assistant_api"
    PYASIC = "pyasic"


class MinerControllerProtocol(Enum):
    """Types of miner controller protocols."""

    WEB = "web"
    RPC = "rpc"
    SSH = "ssh"
