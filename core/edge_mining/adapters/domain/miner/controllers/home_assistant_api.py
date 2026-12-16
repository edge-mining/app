"""
Home Assistant API adapter (Implementation of Feature Ports) that provides
miner features from Home Assistant entities: the smart plug powering the miner,
an external fan, temperature sensors in the air flow, ...

Which features the controller provides depends on its configuration: only the
features mapped to an entity are exposed to the miner.
"""

import math
from typing import List, Optional, Tuple, cast

from edge_mining.adapters.infrastructure.homeassistant.homeassistant_api import (
    ServiceHomeAssistantAPI,
)
from edge_mining.domain.common import Watts
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import MinerFeatureType, PowerStatus
from edge_mining.domain.miner.exceptions import MinerControllerConfigurationError, MinerControllerError
from edge_mining.domain.miner.ports import (
    ExternalFanControlPort,
    ExternalFanSpeedMonitorPort,
    InletTemperatureMonitorPort,
    OutletTemperatureMonitorPort,
    PowerControlPort,
    PowerMonitorPort,
    PowerStatusMonitorPort,
)
from edge_mining.domain.miner.value_objects import FanSpeed, Temperature
from edge_mining.shared.adapter_configs.miner import (
    HomeAssistantFeatureEntity,
    MinerControllerHomeAssistantAPIConfig,
)
from edge_mining.shared.external_services.common import ExternalServiceAdapter
from edge_mining.shared.external_services.ports import ExternalServicePort
from edge_mining.shared.interfaces.config import Configuration
from edge_mining.shared.interfaces.factories import MinerControllerAdapterFactory
from edge_mining.shared.logging.port import LoggerPort

FAN_DOMAIN = "fan"


class HomeAssistantAPIMinerControllerAdapterFactory(MinerControllerAdapterFactory):
    """
    Create a factory for the Home Assistant API Miner Controller Adapter.
    This factory is used to create instances of the adapter.
    """

    def __init__(self):
        self._miner: Optional[Miner] = None

    def from_miner(self, miner: Miner):
        """Set the miner for this controller."""
        self._miner = miner

    def create(
        self,
        config: Optional[Configuration],
        logger: Optional[LoggerPort],
        external_service: Optional[ExternalServicePort],
    ) -> "HomeAssistantAPIMinerController":
        """Create a miner controller adapter instance."""

        # Needs to have the Home Assistant API service as external_service
        if not external_service:
            raise MinerControllerError("HomeAssistantAPI Service is required for Home Assistant API Miner Controller.")

        if not external_service.external_service_type == ExternalServiceAdapter.HOME_ASSISTANT_API:
            raise MinerControllerError("External service must be of type HomeAssistantAPI")

        if not isinstance(config, MinerControllerHomeAssistantAPIConfig):
            raise MinerControllerConfigurationError("Invalid configuration for Home Assistant API Miner Controller.")

        return HomeAssistantAPIMinerController(
            home_assistant=cast(ServiceHomeAssistantAPI, external_service),
            config=config,
            logger=logger,
        )


class HomeAssistantAPIMinerController(
    PowerMonitorPort,
    PowerStatusMonitorPort,
    PowerControlPort,
    ExternalFanControlPort,
    ExternalFanSpeedMonitorPort,
    InletTemperatureMonitorPort,
    OutletTemperatureMonitorPort,
):
    """Provides miner features from Home Assistant entities.

    Implements every port it can serve, but exposes only the features mapped
    to an entity in its configuration.
    """

    def __init__(
        self,
        home_assistant: ServiceHomeAssistantAPI,
        config: MinerControllerHomeAssistantAPIConfig,
        logger: Optional[LoggerPort] = None,
    ):
        self.home_assistant = home_assistant
        self.config = config
        self.logger = logger

        if self.logger:
            mapped = ", ".join(f"{m.feature_type.value}={m.entity_id}" for m in self.config.features)
            self.logger.debug(f"Home Assistant miner controller entities: {mapped or 'none'}")

    def supported_features(self) -> List[MinerFeatureType]:
        """Only the features mapped to an entity, among those the class implements."""
        implemented = self.__class__.get_supported_features()
        return [m.feature_type for m in self.config.features if m.feature_type in implemented]

    # --- Helpers ---

    def _entity(self, feature_type: MinerFeatureType) -> HomeAssistantFeatureEntity:
        mapping = self.config.entity_for(feature_type)
        if not mapping:
            raise MinerControllerConfigurationError(f"No Home Assistant entity configured for {feature_type.value}.")
        return mapping

    async def _read_switch(self, feature_type: MinerFeatureType) -> PowerStatus:
        mapping = self._entity(feature_type)
        state, _ = await self.home_assistant.get_entity_state(mapping.entity_id)
        value = self.home_assistant.parse_bool(state, mapping.entity_id)
        if value is None:
            return PowerStatus.UNKNOWN
        return PowerStatus.ON if value else PowerStatus.OFF

    async def _switch(self, feature_type: MinerFeatureType, on: bool) -> bool:
        mapping = self._entity(feature_type)
        if self.logger:
            self.logger.debug(f"Turning {'on' if on else 'off'} {mapping.entity_id} ({feature_type.value})...")
        success = await self.home_assistant.set_entity_state(mapping.entity_id, str(on))
        if self.logger:
            self.logger.debug(f"Command sent to {mapping.entity_id}. Success: {success}")
        return success

    async def _read_number(self, feature_type: MinerFeatureType) -> Optional[Tuple[float, Optional[str]]]:
        """The numeric state of the entity and its unit (configured, or the one reported by Home Assistant)."""
        mapping = self._entity(feature_type)
        state, reported_unit = await self.home_assistant.get_entity_state(mapping.entity_id)
        if state is None:
            return None
        try:
            value = float(state)
        except (TypeError, ValueError):
            if self.logger:
                self.logger.warning(f"Non numeric state '{state}' for entity '{mapping.entity_id}'.")
            return None
        if math.isnan(value):
            return None
        return value, mapping.unit or reported_unit

    async def _read_temperature(self, feature_type: MinerFeatureType) -> Optional[Temperature]:
        reading = await self._read_number(feature_type)
        if reading is None:
            return None
        value, unit = reading
        return Temperature(value=value, unit=unit or "°C")

    # --- PowerMonitorPort ---

    async def get_power(self) -> Optional[Watts]:
        """Gets the current power consumption, if available."""
        mapping = self._entity(MinerFeatureType.POWER_MONITORING)
        state, reported_unit = await self.home_assistant.get_entity_state(mapping.entity_id)
        return self.home_assistant.parse_power(state, mapping.unit or reported_unit or "W", mapping.entity_id)

    # --- PowerStatusMonitorPort ---

    async def get_power_status(self) -> PowerStatus:
        """Gets whether the smart plug powering the miner is on or off."""
        return await self._read_switch(MinerFeatureType.POWER_STATUS_MONITORING)

    # --- PowerControlPort ---

    async def power_on(self) -> bool:
        """Powers the miner on through its smart plug. Returns True on success."""
        return await self._switch(MinerFeatureType.POWER_CONTROL, True)

    async def power_off(self) -> bool:
        """Powers the miner off through its smart plug. Returns True on success."""
        return await self._switch(MinerFeatureType.POWER_CONTROL, False)

    # --- ExternalFanControlPort ---

    async def turn_on_external_fan(self) -> bool:
        """Turns the external fan on. Returns True on success."""
        return await self._switch(MinerFeatureType.EXTERNAL_FAN_CONTROL, True)

    async def turn_off_external_fan(self) -> bool:
        """Turns the external fan off. Returns True on success."""
        return await self._switch(MinerFeatureType.EXTERNAL_FAN_CONTROL, False)

    async def get_external_fan_status(self) -> PowerStatus:
        """Gets whether the external fan is on or off."""
        return await self._read_switch(MinerFeatureType.EXTERNAL_FAN_CONTROL)

    async def set_external_fan_speed(self, speed_percent: float) -> bool:
        """Sets the external fan speed as a percentage (0-100).

        A fan entity gets the percentage; any other entity (a plug, a switch)
        turns off at 0 and on above 0.
        """
        speed = max(0.0, min(100.0, speed_percent))
        mapping = self._entity(MinerFeatureType.EXTERNAL_FAN_CONTROL)
        if speed <= 0:
            return await self.turn_off_external_fan()
        if mapping.entity_id.split(".")[0] == FAN_DOMAIN:
            return await self.home_assistant.set_fan_percentage(mapping.entity_id, round(speed))
        return await self.turn_on_external_fan()

    # --- ExternalFanSpeedMonitorPort ---

    async def get_external_fan_speed(self) -> Optional[FanSpeed]:
        """Gets the current external fan speed, if available."""
        reading = await self._read_number(MinerFeatureType.FAN_SPEED_EXTERNAL_MONITORING)
        if reading is None:
            return None
        value, unit = reading
        return FanSpeed(value=value, unit=unit or "RPM")

    # --- InletTemperatureMonitorPort ---

    async def get_inlet_temperature(self) -> Optional[Temperature]:
        """Gets the current inlet air temperature, if available."""
        return await self._read_temperature(MinerFeatureType.INLET_TEMPERATURE_MONITORING)

    # --- OutletTemperatureMonitorPort ---

    async def get_outlet_temperature(self) -> Optional[Temperature]:
        """Gets the current outlet air temperature, if available."""
        return await self._read_temperature(MinerFeatureType.OUTLET_TEMPERATURE_MONITORING)
