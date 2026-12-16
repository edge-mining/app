"""
Collection of adapters configuration for the miner domain
of the Edge Mining application.
"""

import ipaddress
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Optional, Tuple

from edge_mining.domain.miner.common import MinerControllerAdapter, MinerControllerProtocol, MinerFeatureType
from edge_mining.domain.miner.value_objects import HashRate
from edge_mining.shared.interfaces.config import MinerControllerConfig


@dataclass(frozen=True)
class MinerControllerDummyConfig(MinerControllerConfig):
    """
    Miner controller configuration. It encapsulate the configuration parameters
    to control a miner with dummy controller.
    """

    initial_status: str = field(default="UNKNOWN")
    power_max: float = field(default=3200.0)
    hashrate_max: HashRate = field(default=HashRate(90, "TH/s"))

    def is_valid(self, adapter_type: MinerControllerAdapter) -> bool:
        """
        Check if the configuration is valid for the given adapter type.
        For Dummy Miner Controller, it is always valid.
        """
        return adapter_type == MinerControllerAdapter.DUMMY

    def to_dict(self) -> dict:
        """Converts the configuration object into a serializable dictionary"""
        return {**asdict(self)}

    @classmethod
    def from_dict(cls, data: dict):
        """Create a configuration object from a dictionary"""
        hashrate_max = HashRate(90, "TH/s")
        if "hashrate_max" in data:
            hashrate_dict: dict = data.get("hashrate_max", None)
            hashrate_max = HashRate(
                value=hashrate_dict.get("value", 0),
                unit=hashrate_dict.get("unit", "TH/s"),
            )
        return MinerControllerDummyConfig(
            initial_status=data.get("initial_status", "UNKNOWN"),
            power_max=data.get("power_max", 3200.0),
            hashrate_max=hashrate_max,
        )


# Features the Home Assistant miner controller can provide, each read from or sent to one entity.
HOME_ASSISTANT_API_CONTROLLER_FEATURES: Tuple[MinerFeatureType, ...] = (
    MinerFeatureType.POWER_CONTROL,
    MinerFeatureType.POWER_STATUS_MONITORING,
    MinerFeatureType.POWER_MONITORING,
    MinerFeatureType.EXTERNAL_FAN_CONTROL,
    MinerFeatureType.FAN_SPEED_EXTERNAL_MONITORING,
    MinerFeatureType.INLET_TEMPERATURE_MONITORING,
    MinerFeatureType.OUTLET_TEMPERATURE_MONITORING,
)


@dataclass(frozen=True)
class HomeAssistantFeatureEntity:
    """The Home Assistant entity that provides one miner feature."""

    feature_type: MinerFeatureType
    entity_id: str
    unit: Optional[str] = None  # None uses the unit reported by Home Assistant

    def to_dict(self) -> dict:
        """Converts the mapping into a serializable dictionary"""
        return {"feature_type": self.feature_type.value, "entity_id": self.entity_id, "unit": self.unit}

    @classmethod
    def from_dict(cls, data: dict) -> "HomeAssistantFeatureEntity":
        """Create a mapping from a dictionary"""
        return cls(
            feature_type=MinerFeatureType(data["feature_type"]),
            entity_id=str(data.get("entity_id", "")).strip(),
            unit=data.get("unit") or None,
        )


@dataclass(frozen=True)
class MinerControllerHomeAssistantAPIConfig(MinerControllerConfig):
    """
    Miner controller configuration. It maps each miner feature the controller
    provides to the Home Assistant entity that serves it (a smart plug powering
    the miner, a plug or fan entity driving an external fan, temperature sensors, ...).
    """

    features: Tuple[HomeAssistantFeatureEntity, ...] = field(default_factory=tuple)

    def entity_for(self, feature_type: MinerFeatureType) -> Optional[HomeAssistantFeatureEntity]:
        """The entity mapped to a feature, if any."""
        for mapping in self.features:
            if mapping.feature_type == feature_type:
                return mapping
        return None

    def is_valid(self, adapter_type: MinerControllerAdapter) -> bool:
        """
        Check if the configuration is valid for the given adapter type.
        It is valid when it maps at least one feature, every feature is supported
        by the controller and mapped once, and every entity ID looks like 'domain.object_id'.
        """
        if adapter_type != MinerControllerAdapter.HOME_ASSISTANT_API or not self.features:
            return False

        feature_types = [mapping.feature_type for mapping in self.features]
        if len(feature_types) != len(set(feature_types)):
            return False

        return all(
            mapping.feature_type in HOME_ASSISTANT_API_CONTROLLER_FEATURES and "." in mapping.entity_id
            for mapping in self.features
        )

    def to_dict(self) -> dict:
        """Converts the configuration object into a serializable dictionary"""
        return {"features": [mapping.to_dict() for mapping in self.features]}

    @classmethod
    def from_dict(cls, data: dict):
        """Create a configuration object from a dictionary.

        Mappings with an unknown feature type are skipped.
        """
        known_types = {feature_type.value for feature_type in MinerFeatureType}
        features = tuple(
            HomeAssistantFeatureEntity.from_dict(item)
            for item in data.get("features", []) or []
            if isinstance(item, dict) and item.get("feature_type") in known_types
        )
        return cls(features=features)


@dataclass(frozen=True)
class MinerControllerPyASICConfig(MinerControllerConfig):
    """
    Miner controller configuration. It encapsulates the configuration parameters
    to control a miner via pyasic.
    """

    ip: str = field(default="192.168.1.100")
    port: Optional[int] = field(default=None)  # None represents "use the default"
    username: Optional[str] = field(default=None)  # None represents "use the default"
    password: Optional[str] = field(default=None)  # None represents "use the default"
    protocol: Optional[MinerControllerProtocol] = field(default=MinerControllerProtocol.WEB)

    def is_valid(self, adapter_type: MinerControllerAdapter) -> bool:
        """
        Check if the configuration is valid for the given adapter type.
        For the pyasic Miner Controller, it is valid if the adapter type matches,
        and the IP is a valid IP address.
        """
        try:
            ipaddress.ip_address(self.ip)
            return adapter_type == MinerControllerAdapter.PYASIC
        except ValueError:
            return False

    def to_dict(self) -> dict:
        """Converts the configuration object into a serializable dictionary"""
        result = asdict(self)

        # Convert all enum values to their string representation
        for key, value in result.items():
            if isinstance(value, Enum):
                result[key] = value.value

        return result

    @classmethod
    def from_dict(cls, data: dict):
        """Create a configuration object from a dictionary"""
        protocol = MinerControllerProtocol.WEB
        if "protocol" in data:
            protocol_value = data.get("protocol")
            if protocol_value:
                # Check if the protocol value is a known miner controller protocol
                is_known_protocol = any(
                    protocol_value == protocol_member.value for protocol_member in MinerControllerProtocol
                )
                protocol = MinerControllerProtocol(protocol_value) if is_known_protocol else MinerControllerProtocol.WEB

        return MinerControllerPyASICConfig(
            ip=data.get("ip", "192.168.1.100"),
            port=data.get("port", None),
            username=data.get("username", None),
            password=data.get("password", None),
            protocol=protocol,
        )
