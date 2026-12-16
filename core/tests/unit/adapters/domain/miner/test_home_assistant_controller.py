"""Tests for the Home Assistant miner controller and its configuration."""

from typing import Dict, List, Optional, Tuple
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from edge_mining.adapters.domain.miner.controllers.dummy import DummyMinerController
from edge_mining.adapters.domain.miner.controllers.home_assistant_api import (
    HomeAssistantAPIMinerController,
    HomeAssistantAPIMinerControllerAdapterFactory,
)
from edge_mining.adapters.domain.miner.schemas import MinerControllerHomeAssistantAPIConfigSchema
from edge_mining.domain.common import Watts
from edge_mining.domain.miner.common import MinerControllerAdapter, MinerFeatureType, PowerStatus
from edge_mining.domain.miner.exceptions import MinerControllerConfigurationError, MinerControllerError
from edge_mining.domain.miner.value_objects import FanSpeed, Temperature
from edge_mining.shared.adapter_configs.miner import (
    HOME_ASSISTANT_API_CONTROLLER_FEATURES,
    HomeAssistantFeatureEntity,
    MinerControllerHomeAssistantAPIConfig,
)
from edge_mining.shared.external_services.common import ExternalServiceAdapter


def _config(*mappings: Tuple[MinerFeatureType, str, Optional[str]]) -> MinerControllerHomeAssistantAPIConfig:
    return MinerControllerHomeAssistantAPIConfig(
        features=tuple(HomeAssistantFeatureEntity(feature_type=f, entity_id=e, unit=u) for f, e, u in mappings)
    )


class FakeHomeAssistant:
    """A Home Assistant service holding entity states in memory."""

    external_service_type = ExternalServiceAdapter.HOME_ASSISTANT_API

    def __init__(self, states: Dict[str, Tuple[Optional[str], Optional[str]]]):
        self.states = states
        self.switched: List[Tuple[str, str]] = []
        self.fan_percentages: List[Tuple[str, int]] = []

    async def get_entity_state(self, entity_id):
        return self.states.get(entity_id, (None, None))

    async def set_entity_state(self, entity_id, state):
        self.switched.append((entity_id, state))
        self.states[entity_id] = ("on" if state == "True" else "off", None)
        return True

    async def set_fan_percentage(self, entity_id, percentage):
        self.fan_percentages.append((entity_id, percentage))
        return True

    def parse_bool(self, state, entity_id_for_log):
        if state is None:
            return None
        return {"on": True, "off": False}.get(state.lower())

    def parse_power(self, state, configured_unit, entity_id_for_log):
        if state is None:
            return None
        value = float(state)
        return Watts(value * 1000 if configured_unit.lower() == "kw" else value)


# --- Configuration ---


class TestConfiguration:
    def test_round_trip(self):
        config = _config(
            (MinerFeatureType.POWER_CONTROL, "switch.miner_plug", None),
            (MinerFeatureType.POWER_MONITORING, "sensor.miner_power", "kW"),
        )
        assert MinerControllerHomeAssistantAPIConfig.from_dict(config.to_dict()) == config

    def test_from_dict_skips_unknown_features(self):
        config = MinerControllerHomeAssistantAPIConfig.from_dict(
            {
                "features": [
                    {"feature_type": "removed_feature", "entity_id": "switch.x"},
                    {"feature_type": "external_fan_control", "entity_id": "switch.fan"},
                ]
            }
        )
        assert [m.feature_type for m in config.features] == [MinerFeatureType.EXTERNAL_FAN_CONTROL]

    def test_valid(self):
        config = _config((MinerFeatureType.EXTERNAL_FAN_CONTROL, "switch.fan", None))
        assert config.is_valid(MinerControllerAdapter.HOME_ASSISTANT_API)
        assert not config.is_valid(MinerControllerAdapter.PYASIC)

    @pytest.mark.parametrize(
        "mappings",
        [
            (),
            ((MinerFeatureType.HASHRATE_MONITORING, "sensor.hashrate", None),),
            ((MinerFeatureType.POWER_CONTROL, "not_an_entity", None),),
            (
                (MinerFeatureType.POWER_CONTROL, "switch.a", None),
                (MinerFeatureType.POWER_CONTROL, "switch.b", None),
            ),
        ],
        ids=["empty", "unsupported feature", "bad entity", "duplicate feature"],
    )
    def test_invalid(self, mappings):
        assert not _config(*mappings).is_valid(MinerControllerAdapter.HOME_ASSISTANT_API)

    def test_schema_to_model(self):
        schema = MinerControllerHomeAssistantAPIConfigSchema(
            features=[{"feature_type": "outlet_temperature_monitoring", "entity_id": " sensor.exhaust ", "unit": ""}]
        )
        assert schema.to_model() == _config((MinerFeatureType.OUTLET_TEMPERATURE_MONITORING, "sensor.exhaust", None))

    @pytest.mark.parametrize(
        "features",
        [
            [],
            [{"feature_type": "mining_control", "entity_id": "switch.x"}],
            [
                {"feature_type": "power_control", "entity_id": "switch.a"},
                {"feature_type": "power_control", "entity_id": "switch.b"},
            ],
        ],
        ids=["empty", "unsupported feature", "duplicate feature"],
    )
    def test_schema_rejects(self, features):
        with pytest.raises(ValidationError):
            MinerControllerHomeAssistantAPIConfigSchema(features=features)


# --- Feature discovery ---


class TestSupportedFeatures:
    def test_class_implements_every_configurable_feature(self):
        assert set(HomeAssistantAPIMinerController.get_supported_features()) == set(
            HOME_ASSISTANT_API_CONTROLLER_FEATURES
        )

    def test_instance_provides_only_mapped_features(self):
        controller = HomeAssistantAPIMinerController(
            home_assistant=FakeHomeAssistant({}),
            config=_config(
                (MinerFeatureType.EXTERNAL_FAN_CONTROL, "switch.fan", None),
                (MinerFeatureType.OUTLET_TEMPERATURE_MONITORING, "sensor.exhaust", None),
            ),
        )
        assert controller.supported_features() == [
            MinerFeatureType.EXTERNAL_FAN_CONTROL,
            MinerFeatureType.OUTLET_TEMPERATURE_MONITORING,
        ]

    def test_other_adapters_provide_every_feature_of_their_class(self):
        dummy = DummyMinerController()
        assert dummy.supported_features() == DummyMinerController.get_supported_features()


# --- Factory ---


class TestFactory:
    def test_requires_home_assistant_service(self):
        factory = HomeAssistantAPIMinerControllerAdapterFactory()
        config = _config((MinerFeatureType.POWER_CONTROL, "switch.plug", None))
        with pytest.raises(MinerControllerError):
            factory.create(config=config, logger=None, external_service=None)

    def test_rejects_other_configurations(self):
        factory = HomeAssistantAPIMinerControllerAdapterFactory()
        with pytest.raises(MinerControllerConfigurationError):
            factory.create(config=MagicMock(), logger=None, external_service=FakeHomeAssistant({}))


# --- Adapter ---


class TestAdapter:
    @pytest.fixture
    def home_assistant(self) -> FakeHomeAssistant:
        return FakeHomeAssistant(
            {
                "switch.miner_plug": ("on", None),
                "sensor.miner_power": ("3.2", "kW"),
                "switch.fan": ("off", None),
                "sensor.fan_rpm": ("2400", None),
                "sensor.intake": ("21.5", "°C"),
                "sensor.exhaust": ("95", "°F"),
            }
        )

    @pytest.fixture
    def controller(self, home_assistant) -> HomeAssistantAPIMinerController:
        return HomeAssistantAPIMinerController(
            home_assistant=home_assistant,
            config=_config(
                (MinerFeatureType.POWER_CONTROL, "switch.miner_plug", None),
                (MinerFeatureType.POWER_STATUS_MONITORING, "switch.miner_plug", None),
                (MinerFeatureType.POWER_MONITORING, "sensor.miner_power", None),
                (MinerFeatureType.EXTERNAL_FAN_CONTROL, "switch.fan", None),
                (MinerFeatureType.FAN_SPEED_EXTERNAL_MONITORING, "sensor.fan_rpm", None),
                (MinerFeatureType.INLET_TEMPERATURE_MONITORING, "sensor.intake", None),
                (MinerFeatureType.OUTLET_TEMPERATURE_MONITORING, "sensor.exhaust", None),
            ),
        )

    @pytest.mark.asyncio
    async def test_power(self, controller, home_assistant):
        assert await controller.get_power_status() == PowerStatus.ON
        assert await controller.get_power() == Watts(3200.0)
        assert await controller.power_off()
        assert home_assistant.switched == [("switch.miner_plug", "False")]
        assert await controller.get_power_status() == PowerStatus.OFF

    @pytest.mark.asyncio
    async def test_external_fan_on_off(self, controller, home_assistant):
        assert await controller.get_external_fan_status() == PowerStatus.OFF
        assert await controller.turn_on_external_fan()
        assert await controller.get_external_fan_status() == PowerStatus.ON
        assert await controller.turn_off_external_fan()
        assert home_assistant.switched == [("switch.fan", "True"), ("switch.fan", "False")]

    @pytest.mark.asyncio
    async def test_external_fan_speed_on_a_switch(self, controller, home_assistant):
        assert await controller.set_external_fan_speed(40)
        assert await controller.set_external_fan_speed(0)
        assert home_assistant.switched == [("switch.fan", "True"), ("switch.fan", "False")]
        assert home_assistant.fan_percentages == []

    @pytest.mark.asyncio
    async def test_external_fan_speed_on_a_fan_entity(self, home_assistant):
        controller = HomeAssistantAPIMinerController(
            home_assistant=home_assistant,
            config=_config((MinerFeatureType.EXTERNAL_FAN_CONTROL, "fan.exhaust", None)),
        )
        assert await controller.set_external_fan_speed(55.4)
        assert home_assistant.fan_percentages == [("fan.exhaust", 55)]

    @pytest.mark.asyncio
    async def test_readings(self, controller):
        assert await controller.get_external_fan_speed() == FanSpeed(value=2400.0, unit="RPM")
        assert await controller.get_inlet_temperature() == Temperature(value=21.5, unit="°C")
        assert await controller.get_outlet_temperature() == Temperature(value=95.0, unit="°F")

    @pytest.mark.asyncio
    async def test_configured_unit_wins(self, home_assistant):
        controller = HomeAssistantAPIMinerController(
            home_assistant=home_assistant,
            config=_config((MinerFeatureType.POWER_MONITORING, "sensor.miner_power", "W")),
        )
        assert await controller.get_power() == Watts(3.2)

    @pytest.mark.asyncio
    async def test_unavailable_entity(self, home_assistant):
        controller = HomeAssistantAPIMinerController(
            home_assistant=home_assistant,
            config=_config(
                (MinerFeatureType.EXTERNAL_FAN_CONTROL, "switch.missing", None),
                (MinerFeatureType.OUTLET_TEMPERATURE_MONITORING, "sensor.missing", None),
            ),
        )
        assert await controller.get_external_fan_status() == PowerStatus.UNKNOWN
        assert await controller.get_outlet_temperature() is None

    @pytest.mark.asyncio
    async def test_unmapped_feature_raises(self, home_assistant):
        controller = HomeAssistantAPIMinerController(
            home_assistant=home_assistant,
            config=_config((MinerFeatureType.EXTERNAL_FAN_CONTROL, "switch.fan", None)),
        )
        with pytest.raises(MinerControllerConfigurationError):
            await controller.power_on()


class TestDummyExternalFan:
    @pytest.mark.asyncio
    async def test_on_off_and_status(self):
        dummy = DummyMinerController()
        assert await dummy.get_external_fan_status() == PowerStatus.OFF
        assert await dummy.turn_on_external_fan()
        assert await dummy.get_external_fan_status() == PowerStatus.ON
        assert await dummy.turn_off_external_fan()
        assert await dummy.get_external_fan_status() == PowerStatus.OFF
