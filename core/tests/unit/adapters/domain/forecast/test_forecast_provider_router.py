"""Endpoint tests for saving a forecast provider with an invalid configuration."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from edge_mining.adapters.domain.forecast.fast_api.router import router
from edge_mining.adapters.infrastructure.api.setup import get_config_service
from edge_mining.domain.common import EntityId
from edge_mining.domain.forecast.common import ForecastProviderAdapter
from edge_mining.domain.forecast.entities import ForecastProvider
from edge_mining.domain.forecast.exceptions import ForecastProviderConfigurationError
from edge_mining.shared.adapter_configs.forecast import ForecastProviderHomeAssistantConfig

PROVIDER_ID = str(uuid.uuid4())
ERROR = "Forecast Provider Solar needs at least one Home Assistant forecast entity."


@pytest.fixture
def config_service() -> MagicMock:
    """Provide a mocked ConfigurationServiceInterface that rejects the configuration."""
    service = MagicMock()
    service.get_forecast_provider.return_value = ForecastProvider(
        id=EntityId(uuid.UUID(PROVIDER_ID)),
        name="Solar",
        adapter_type=ForecastProviderAdapter.HOME_ASSISTANT_API,
        config=ForecastProviderHomeAssistantConfig(entity_forecast_energy_today="sensor.energy_today"),
    )
    service.create_forecast_provider = AsyncMock(side_effect=ForecastProviderConfigurationError(ERROR))
    service.update_forecast_provider = AsyncMock(side_effect=ForecastProviderConfigurationError(ERROR))
    return service


@pytest.fixture
def client(config_service: MagicMock) -> TestClient:
    """Provide a TestClient wired to the mocked service."""
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_config_service] = lambda: config_service
    return TestClient(app)


class TestSaveForecastProviderWithInvalidConfiguration:
    """An invalid configuration is reported as a client error, with its reason."""

    def test_create_returns_400(self, client):
        response = client.post(
            "/api/v1/forecast-providers",
            json={"name": "Solar", "adapter_type": "home_assistant_api", "config": {}},
        )

        assert response.status_code == 400
        assert response.json()["detail"] == ERROR

    def test_update_returns_400(self, client):
        response = client.put(
            f"/api/v1/forecast-providers/{PROVIDER_ID}",
            json={"name": "Solar", "config": {"entity_forecast_energy_today": ""}},
        )

        assert response.status_code == 400
        assert response.json()["detail"] == ERROR
