"""Endpoint tests for the external services API router."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from edge_mining.adapters.infrastructure.api.setup import get_adapter_service, get_config_service
from edge_mining.adapters.infrastructure.external_services.fast_api.router import router
from edge_mining.shared.external_services.exceptions import ExternalServiceError
from edge_mining.shared.external_services.value_objects import ExternalServiceEntity

URL = f"/api/v1/external-services/{uuid.uuid4()}/entities"


@pytest.fixture
def config_service() -> MagicMock:
    """Provide a mocked ConfigurationServiceInterface."""
    return MagicMock()


@pytest.fixture
def external_service() -> MagicMock:
    """Provide a mocked ExternalServicePort."""
    return MagicMock()


@pytest.fixture
def adapter_service(external_service: MagicMock) -> MagicMock:
    """Provide a mocked AdapterServiceInterface."""
    service = MagicMock()
    service.get_external_service = AsyncMock(return_value=external_service)
    return service


@pytest.fixture
def client(config_service: MagicMock, adapter_service: MagicMock) -> TestClient:
    """Provide a TestClient wired to the mocked services."""
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_config_service] = lambda: config_service
    app.dependency_overrides[get_adapter_service] = lambda: adapter_service
    return TestClient(app)


class TestGetExternalServiceEntities:
    """Tests for GET /external-services/{service_id}/entities."""

    def test_returns_entities(self, client, external_service):
        external_service.list_entities = AsyncMock(
            return_value=[ExternalServiceEntity(entity_id="sensor.miner_power", name="Miner power", unit="W")]
        )

        response = client.get(URL)

        assert response.status_code == 200
        assert response.json() == [
            {
                "entity_id": "sensor.miner_power",
                "name": "Miner power",
                "unit": "W",
                "integration": None,
                "key": None,
                "config_entry_id": None,
            }
        ]

    def test_returns_integration_details(self, client, external_service):
        external_service.list_entities = AsyncMock(
            return_value=[
                ExternalServiceEntity(
                    entity_id="sensor.power_production_now",
                    name="Estimated power production - now",
                    unit="W",
                    integration="forecast_solar",
                    key="power_production_now",
                    config_entry_id="entry-1",
                )
            ]
        )

        entity = client.get(URL).json()[0]

        assert entity["integration"] == "forecast_solar"
        assert entity["key"] == "power_production_now"
        assert entity["config_entry_id"] == "entry-1"

    def test_unknown_service_returns_404(self, client, config_service):
        config_service.get_external_service.return_value = None

        assert client.get(URL).status_code == 404

    def test_unreachable_service_returns_503(self, client, external_service):
        external_service.list_entities = AsyncMock(side_effect=ExternalServiceError("not connected"))

        assert client.get(URL).status_code == 503

    def test_uninitialized_service_returns_503(self, client, adapter_service):
        adapter_service.get_external_service.return_value = None

        assert client.get(URL).status_code == 503
