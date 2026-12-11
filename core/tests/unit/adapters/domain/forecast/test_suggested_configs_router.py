"""Endpoint tests for the forecast provider suggested configurations."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from edge_mining.adapters.domain.forecast.fast_api.router import router
from edge_mining.adapters.infrastructure.api.setup import get_adapter_service, get_config_service
from edge_mining.shared.external_services.exceptions import ExternalServiceError
from edge_mining.shared.external_services.value_objects import (
    ExternalServiceEntity,
    ExternalServiceIntegrationEntry,
)

SERVICE_ID = str(uuid.uuid4())
URL = f"/api/v1/forecast-providers/types/home_assistant_api/suggested-configs?external_service_id={SERVICE_ID}"


@pytest.fixture
def config_service() -> MagicMock:
    """Provide a mocked ConfigurationServiceInterface."""
    return MagicMock()


@pytest.fixture
def external_service() -> MagicMock:
    """Provide a mocked Home Assistant external service with one Forecast.Solar sensor."""
    service = MagicMock()
    service.list_entities = AsyncMock(
        return_value=[
            ExternalServiceEntity(
                entity_id="sensor.energy_production_today",
                name="Estimated energy production - today",
                unit="kWh",
                integration="forecast_solar",
                key="energy_production_today",
                config_entry_id="entry-1",
            )
        ]
    )
    service.list_integration_entries = AsyncMock(
        return_value=[ExternalServiceIntegrationEntry(entry_id="entry-1", integration="forecast_solar", title="Roof")]
    )
    return service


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


class TestGetForecastProviderSuggestedConfigs:
    """Tests for GET /forecast-providers/types/{adapter_type}/suggested-configs."""

    def test_returns_the_detected_integration(self, client):
        response = client.get(URL)

        assert response.status_code == 200
        [suggestion] = response.json()
        assert suggestion["integration"] == "forecast_solar"
        assert suggestion["integration_name"] == "Forecast.Solar"
        assert suggestion["entry_id"] == "entry-1"
        assert suggestion["title"] == "Roof"
        assert suggestion["config"] == {
            "entity_forecast_energy_today": "sensor.energy_production_today",
            "unit_forecast_energy_today": "kWh",
        }
        assert len(suggestion["missing_fields"]) == 8

    def test_adapters_without_integrations_return_nothing(self, client, adapter_service):
        url = URL.replace("home_assistant_api", "dummy_solar")

        response = client.get(url)

        assert response.status_code == 200
        assert response.json() == []
        adapter_service.get_external_service.assert_not_awaited()

    def test_unknown_service_returns_404(self, client, config_service):
        config_service.get_external_service.return_value = None

        assert client.get(URL).status_code == 404

    def test_unavailable_service_returns_503(self, client, adapter_service):
        adapter_service.get_external_service = AsyncMock(return_value=None)

        assert client.get(URL).status_code == 503

    def test_unreachable_service_returns_503(self, client, external_service):
        external_service.list_entities = AsyncMock(side_effect=ExternalServiceError("not connected"))

        assert client.get(URL).status_code == 503

    def test_requires_the_external_service(self, client):
        url = URL.split("?")[0]

        assert client.get(url).status_code == 422
