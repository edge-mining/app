"""Unit tests for the Home Assistant API external service."""

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant_api import State

from edge_mining.adapters.infrastructure.homeassistant.homeassistant_api import ServiceHomeAssistantAPI
from edge_mining.shared.external_services.exceptions import ExternalServiceError
from edge_mining.shared.external_services.value_objects import ExternalServiceEntity


@pytest.fixture
def service() -> ServiceHomeAssistantAPI:
    """Provide a service with a mocked Home Assistant client."""
    service = ServiceHomeAssistantAPI(api_url="http://ha.local:8123", token="token", logger=MagicMock())
    service.client = MagicMock()
    return service


class TestListEntities:
    """Tests for ServiceHomeAssistantAPI.list_entities."""

    @pytest.mark.asyncio
    async def test_maps_and_sorts_entities(self, service):
        service.client.async_get_states = AsyncMock(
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
        service.client.async_get_states = AsyncMock(return_value=(State(entity_id="sensor.raw", state="1"),))

        assert await service.list_entities() == [ExternalServiceEntity(entity_id="sensor.raw", name="sensor.raw")]

    @pytest.mark.asyncio
    async def test_raises_when_not_connected(self, service):
        service.client = None

        with pytest.raises(ExternalServiceError):
            await service.list_entities()

    @pytest.mark.asyncio
    async def test_raises_when_request_fails(self, service):
        service.client.async_get_states = AsyncMock(side_effect=ConnectionError("boom"))

        with pytest.raises(ExternalServiceError):
            await service.list_entities()
