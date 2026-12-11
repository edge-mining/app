"""Unit tests for the forecast provider configuration checks on ConfigurationService."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from edge_mining.application.services.configuration_service import ConfigurationService
from edge_mining.domain.common import EntityId
from edge_mining.domain.forecast.common import ForecastProviderAdapter
from edge_mining.domain.forecast.entities import ForecastProvider
from edge_mining.domain.forecast.exceptions import ForecastProviderConfigurationError
from edge_mining.shared.adapter_configs.forecast import ForecastProviderHomeAssistantConfig
from edge_mining.shared.infrastructure import PersistenceSettings


@pytest.fixture
def mock_persistence():
    ps = MagicMock(spec=PersistenceSettings)
    for repo_name in [
        "external_service_repo",
        "energy_source_repo",
        "energy_monitor_repo",
        "miner_repo",
        "miner_controller_repo",
        "policy_repo",
        "optimization_unit_repo",
        "forecast_provider_repo",
        "energy_load_forecast_provider_repo",
        "energy_load_history_provider_repo",
        "home_profile_repo",
        "mining_performance_tracker_repo",
        "notifier_repo",
        "settings_repo",
        "climate_zone_repo",
        "climate_monitor_repo",
    ]:
        repo = MagicMock()
        repo.get_all.return_value = []
        repo.get_by_id.return_value = None
        setattr(ps, repo_name, repo)
    return ps


@pytest.fixture
def service(mock_persistence):
    bus = AsyncMock()
    bus.publish = AsyncMock()
    return ConfigurationService(persistence_settings=mock_persistence, event_bus=bus, logger=MagicMock())


class TestHomeAssistantForecastConfigValidity:
    """Every entity is optional, but at least one must be set."""

    def test_empty_configuration_is_not_valid(self):
        config = ForecastProviderHomeAssistantConfig()

        assert not config.has_entities()
        assert not config.is_valid(ForecastProviderAdapter.HOME_ASSISTANT_API)

    def test_blank_entities_are_not_counted(self):
        config = ForecastProviderHomeAssistantConfig(entity_forecast_energy_today="   ")

        assert not config.is_valid(ForecastProviderAdapter.HOME_ASSISTANT_API)

    def test_one_entity_is_enough(self):
        config = ForecastProviderHomeAssistantConfig(entity_forecast_energy_tomorrow="sensor.energy_tomorrow")

        assert config.has_entities()
        assert config.is_valid(ForecastProviderAdapter.HOME_ASSISTANT_API)

    def test_other_adapter_type_is_not_valid(self):
        config = ForecastProviderHomeAssistantConfig(entity_forecast_energy_today="sensor.energy_today")

        assert not config.is_valid(ForecastProviderAdapter.DUMMY_SOLAR)


class TestHomeAssistantForecastProviderSave:
    """Saving a Home Assistant forecast provider with no entities is rejected."""

    @pytest.mark.asyncio
    async def test_create_without_entities_is_rejected(self, service, mock_persistence):
        with pytest.raises(ForecastProviderConfigurationError, match="at least one Home Assistant forecast entity"):
            await service.create_forecast_provider(
                name="Solar",
                adapter_type=ForecastProviderAdapter.HOME_ASSISTANT_API,
                config=ForecastProviderHomeAssistantConfig(),
            )

        mock_persistence.forecast_provider_repo.add.assert_not_called()

    @pytest.mark.asyncio
    async def test_create_with_partial_entities_is_saved(self, service, mock_persistence):
        provider = await service.create_forecast_provider(
            name="Solar",
            adapter_type=ForecastProviderAdapter.HOME_ASSISTANT_API,
            config=ForecastProviderHomeAssistantConfig(entity_forecast_energy_today="sensor.energy_today"),
        )

        mock_persistence.forecast_provider_repo.add.assert_called_once_with(provider)

    @pytest.mark.asyncio
    async def test_update_removing_every_entity_is_rejected(self, service, mock_persistence):
        provider_id = EntityId(uuid.uuid4())
        mock_persistence.forecast_provider_repo.get_by_id.return_value = ForecastProvider(
            id=provider_id,
            name="Solar",
            adapter_type=ForecastProviderAdapter.HOME_ASSISTANT_API,
            config=ForecastProviderHomeAssistantConfig(entity_forecast_energy_today="sensor.energy_today"),
        )

        with pytest.raises(ForecastProviderConfigurationError, match="at least one Home Assistant forecast entity"):
            await service.update_forecast_provider(
                provider_id=provider_id,
                name="Solar",
                adapter_type=ForecastProviderAdapter.HOME_ASSISTANT_API,
                config=ForecastProviderHomeAssistantConfig(),
            )

        mock_persistence.forecast_provider_repo.update.assert_not_called()
