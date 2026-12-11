"""Unit tests for the Home Assistant API external service."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant_api import State

from edge_mining.adapters.infrastructure.homeassistant.homeassistant_api import ServiceHomeAssistantAPI
from edge_mining.shared.external_services.exceptions import ExternalServiceError
from edge_mining.shared.external_services.value_objects import (
    ExternalServiceEntity,
    ExternalServiceIntegrationEntry,
)


@pytest.fixture
def service() -> ServiceHomeAssistantAPI:
    """Provide a service with a mocked Home Assistant client."""
    service = ServiceHomeAssistantAPI(api_url="http://ha.local:8123", token="token", logger=MagicMock())
    service.client = MagicMock()
    # No WebSocket in unit tests: the registry is empty unless a test sets it.
    service._fetch_registry = AsyncMock(return_value=({}, []))
    return service


FORECAST_ENTRY = ExternalServiceIntegrationEntry(entry_id="entry-1", integration="forecast_solar", title="South roof")


class TestListEntities:
    """Tests for ServiceHomeAssistantAPI.list_entities."""

    @pytest.mark.asyncio
    async def test_maps_and_sorts_entities(self, service):
        service.client.get_states = AsyncMock(
            return_value=(
                State(entity_id="switch.shelly_1234", state="on", attributes={"friendly_name": "Garage socket"}),
                State(
                    entity_id="sensor.miner_power",
                    state="3200",
                    attributes={"friendly_name": "Miner power", "unit_of_measurement": "W"},
                ),
            )
        )

        assert await service.list_entities() == [
            ExternalServiceEntity(entity_id="sensor.miner_power", name="Miner power", unit="W"),
            ExternalServiceEntity(entity_id="switch.shelly_1234", name="Garage socket", unit=None),
        ]

    @pytest.mark.asyncio
    async def test_falls_back_to_entity_id_without_friendly_name(self, service):
        service.client.get_states = AsyncMock(return_value=(State(entity_id="sensor.raw", state="1"),))

        assert await service.list_entities() == [ExternalServiceEntity(entity_id="sensor.raw", name="sensor.raw")]

    @pytest.mark.asyncio
    async def test_raises_when_not_connected(self, service):
        service.client = None

        with pytest.raises(ExternalServiceError):
            await service.list_entities()

    @pytest.mark.asyncio
    async def test_raises_when_request_fails(self, service):
        service.client.get_states = AsyncMock(side_effect=ConnectionError("boom"))

        with pytest.raises(ExternalServiceError):
            await service.list_entities()


class TestEntityRegistry:
    """Tests for the integration details read from the entity registry."""

    @pytest.mark.asyncio
    async def test_entities_carry_integration_details(self, service):
        service.client.get_states = AsyncMock(
            return_value=(
                State(entity_id="sensor.power_production_now", state="1200", attributes={"unit_of_measurement": "W"}),
                State(entity_id="sensor.miner_power", state="3200"),
            )
        )
        service._fetch_registry = AsyncMock(
            return_value=(
                {"sensor.power_production_now": ("forecast_solar", "power_production_now", "entry-1")},
                [FORECAST_ENTRY],
            )
        )

        entities = await service.list_entities()

        assert entities[1] == ExternalServiceEntity(
            entity_id="sensor.power_production_now",
            name="sensor.power_production_now",
            unit="W",
            integration="forecast_solar",
            key="power_production_now",
            config_entry_id="entry-1",
        )
        assert entities[0].integration is None

    @pytest.mark.asyncio
    async def test_registry_failure_keeps_plain_entities(self, service):
        service.client.get_states = AsyncMock(return_value=(State(entity_id="sensor.raw", state="1"),))
        service._fetch_registry = AsyncMock(side_effect=ConnectionError("websocket refused"))

        assert await service.list_entities() == [ExternalServiceEntity(entity_id="sensor.raw", name="sensor.raw")]
        assert await service.list_integration_entries() == []
        service.logger.warning.assert_called()

    @pytest.mark.asyncio
    async def test_registry_is_cached(self, service):
        service._fetch_registry = AsyncMock(return_value=({}, [FORECAST_ENTRY]))

        assert await service.list_integration_entries() == [FORECAST_ENTRY]
        assert await service.list_integration_entries() == [FORECAST_ENTRY]
        service._fetch_registry.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_disconnect_drops_the_cache(self, service):
        service._fetch_registry = AsyncMock(return_value=({}, [FORECAST_ENTRY]))
        await service.list_integration_entries()

        await service.disconnect()

        assert service._registry_cache is None

    @pytest.mark.asyncio
    async def test_integration_entries_require_a_connection(self, service):
        service.client = None

        with pytest.raises(ExternalServiceError):
            await service.list_integration_entries()

    @pytest.mark.asyncio
    async def test_fetch_reads_registry_and_config_entries_over_websocket(self):
        service = ServiceHomeAssistantAPI(api_url="http://ha.local:8123/", token="token", logger=MagicMock())
        ws = MagicMock()
        ws.list_entity_registry = AsyncMock(
            return_value=(
                SimpleNamespace(
                    entity_id="sensor.energy_production_today",
                    platform="forecast_solar",
                    translation_key="energy_production_today",
                    config_entry_id="entry-1",
                ),
            )
        )
        ws.get_config_entries = AsyncMock(
            return_value=(SimpleNamespace(entry_id="entry-1", domain="forecast_solar", title="South roof"),)
        )
        ws_client = MagicMock()
        ws_client.return_value.__aenter__ = AsyncMock(return_value=ws)
        ws_client.return_value.__aexit__ = AsyncMock(return_value=None)

        with patch(
            "edge_mining.adapters.infrastructure.homeassistant.homeassistant_api.AsyncWebsocketClient", ws_client
        ):
            registry, entries = await service._fetch_registry()

        ws_client.assert_called_once_with("http://ha.local:8123/api/websocket", "token")
        assert registry == {"sensor.energy_production_today": ("forecast_solar", "energy_production_today", "entry-1")}
        assert entries == [FORECAST_ENTRY]
