"""Endpoint tests for GET /energy-sources/{source_id}/state."""

import uuid
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from edge_mining.adapters.domain.energy.fast_api.router import router
from edge_mining.adapters.infrastructure.api.setup import get_adapter_service, get_config_service
from edge_mining.domain.common import Percentage, Timestamp, WattHours, Watts
from edge_mining.domain.energy.value_objects import BatteryState, EnergyStateSnapshot, GridState, LoadState

SOURCE_ID = uuid.uuid4()
URL = f"/api/v1/energy-sources/{SOURCE_ID}/state"
NOW = Timestamp(datetime(2026, 12, 7, 12, 0, 0))


def snapshot(with_storage: bool = True) -> EnergyStateSnapshot:
    """A snapshot of a solar system with battery and grid."""
    return EnergyStateSnapshot(
        production=Watts(1840.0),
        consumption=LoadState(current_power=Watts(620.0), timestamp=NOW),
        battery=(
            BatteryState(
                state_of_charge=Percentage(78.0),
                remaining_capacity=WattHours(11700.0),
                current_power=Watts(450.0),
                timestamp=NOW,
            )
            if with_storage
            else None
        ),
        grid=GridState(current_power=Watts(-770.0), timestamp=NOW) if with_storage else None,
        external_source=None,
        timestamp=NOW,
    )


@pytest.fixture
def energy_source() -> MagicMock:
    """Provide an energy source linked to an energy monitor."""
    source = MagicMock()
    source.name = "Roof"
    source.energy_monitor_id = uuid.uuid4()
    return source


@pytest.fixture
def config_service(energy_source: MagicMock) -> MagicMock:
    """Provide a mocked ConfigurationServiceInterface."""
    service = MagicMock()
    service.get_energy_source.return_value = energy_source
    return service


@pytest.fixture
def energy_monitor() -> MagicMock:
    """Provide a mocked EnergyMonitorPort."""
    monitor = MagicMock()
    monitor.get_current_energy_state = AsyncMock(return_value=snapshot())
    return monitor


@pytest.fixture
def adapter_service(energy_monitor: MagicMock) -> MagicMock:
    """Provide a mocked AdapterServiceInterface."""
    service = MagicMock()
    service.get_energy_monitor = AsyncMock(return_value=energy_monitor)
    return service


@pytest.fixture
def client(config_service: MagicMock, adapter_service: MagicMock) -> TestClient:
    """Provide a TestClient wired to the mocked services."""
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.dependency_overrides[get_config_service] = lambda: config_service
    app.dependency_overrides[get_adapter_service] = lambda: adapter_service
    return TestClient(app)


class TestGetEnergySourceState:
    """Tests for GET /energy-sources/{source_id}/state."""

    def test_returns_the_monitor_readings(self, client, adapter_service, energy_source):
        response = client.get(URL)

        assert response.status_code == 200
        body = response.json()
        assert body["production"] == 1840.0
        assert body["consumption"]["current_power"] == 620.0
        assert body["battery"]["state_of_charge"] == 78.0
        assert body["battery"]["current_power"] == 450.0
        assert body["grid"]["current_power"] == -770.0
        assert body["timestamp"].startswith("2026-12-07T12:00:00")
        adapter_service.get_energy_monitor.assert_awaited_once_with(energy_source)

    def test_battery_and_grid_are_optional(self, client, energy_monitor):
        energy_monitor.get_current_energy_state = AsyncMock(return_value=snapshot(with_storage=False))

        body = client.get(URL).json()

        assert body["battery"] is None
        assert body["grid"] is None

    def test_unknown_source_returns_404(self, client, config_service):
        config_service.get_energy_source.return_value = None

        assert client.get(URL).status_code == 404

    def test_source_without_monitor_returns_409(self, client, energy_source, adapter_service):
        energy_source.energy_monitor_id = None

        assert client.get(URL).status_code == 409
        adapter_service.get_energy_monitor.assert_not_awaited()

    def test_unavailable_monitor_returns_503(self, client, adapter_service):
        adapter_service.get_energy_monitor = AsyncMock(return_value=None)

        assert client.get(URL).status_code == 503

    def test_monitor_without_readings_returns_503(self, client, energy_monitor):
        energy_monitor.get_current_energy_state = AsyncMock(return_value=None)

        assert client.get(URL).status_code == 503

    def test_failing_monitor_returns_503(self, client, energy_monitor):
        energy_monitor.get_current_energy_state = AsyncMock(side_effect=ConnectionError("unreachable"))

        response = client.get(URL)

        assert response.status_code == 503
        assert "unreachable" in response.json()["detail"]
