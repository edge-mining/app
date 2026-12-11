"""Tests for the Home Assistant service on top of the homeassistant_api async client."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant_api import History, State
from homeassistant_api.errors import EndpointNotFoundError
from niquests.exceptions import ConnectionError as NiquestsConnectionError

from edge_mining.adapters.infrastructure.homeassistant import homeassistant_api as module
from edge_mining.adapters.infrastructure.homeassistant.homeassistant_api import ServiceHomeAssistantAPI
from edge_mining.domain.common import Timestamp


def _service() -> ServiceHomeAssistantAPI:
    return ServiceHomeAssistantAPI(api_url="http://ha.local:8123/", token="token", logger=MagicMock())


def _entity(entity_id: str, state: str, unit=None) -> SimpleNamespace:
    attributes = {"unit_of_measurement": unit} if unit else {}
    return SimpleNamespace(entity_id=entity_id, state=SimpleNamespace(state=state, attributes=attributes))


class TestConnection:
    @pytest.mark.asyncio
    async def test_connect_builds_async_client_on_api_url(self, monkeypatch):
        client = MagicMock()
        client.get_config = AsyncMock(return_value={})
        factory = MagicMock(return_value=client)
        monkeypatch.setattr(module, "AsyncClient", factory)

        service = _service()
        await service.connect()

        assert service.client is client
        args, kwargs = factory.call_args
        assert args == ("http://ha.local:8123/api", "token")
        assert kwargs["session"] is service._session
        await service.disconnect()

    @pytest.mark.asyncio
    async def test_unreachable_server_leaves_no_client_and_closes_the_session(self, monkeypatch):
        client = MagicMock()
        client.get_config = AsyncMock(side_effect=NiquestsConnectionError("refused"))
        monkeypatch.setattr(module, "AsyncClient", MagicMock(return_value=client))
        session = MagicMock()
        session.close = AsyncMock()
        monkeypatch.setattr(module, "AsyncSession", MagicMock(return_value=session))

        service = _service()
        await service.connect()

        assert service.client is None
        assert service._session is None
        session.close.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_disconnect_closes_the_session(self):
        service = _service()
        session = MagicMock()
        session.close = AsyncMock()
        service._session = session
        service.client = MagicMock()

        await service.disconnect()

        session.close.assert_awaited_once()
        assert service.client is None


class TestEntityState:
    @pytest.mark.asyncio
    async def test_returns_state_and_unit(self):
        service = _service()
        service.client = MagicMock()
        service.client.get_entity = AsyncMock(return_value=_entity("sensor.pv", "1234", "W"))

        assert await service.get_entity_state("sensor.pv") == ("1234", "W")
        service.client.get_entity.assert_awaited_once_with(entity_id="sensor.pv")

    @pytest.mark.asyncio
    async def test_unavailable_state_is_missing(self):
        service = _service()
        service.client = MagicMock()
        service.client.get_entity = AsyncMock(return_value=_entity("sensor.pv", "unavailable"))

        assert await service.get_entity_state("sensor.pv") == (None, None)

    @pytest.mark.asyncio
    async def test_unknown_entity_is_missing(self):
        service = _service()
        service.client = MagicMock()
        service.client.get_entity = AsyncMock(side_effect=EndpointNotFoundError("not found"))

        assert await service.get_entity_state("sensor.nope") == (None, None)


class TestSetEntityState:
    @pytest.mark.asyncio
    async def test_turns_a_switch_on_through_its_service(self, monkeypatch):
        monkeypatch.setattr(module.asyncio, "sleep", AsyncMock())
        service = _service()
        service.client = MagicMock()
        service.client.get_domain = AsyncMock(
            return_value=SimpleNamespace(services={"turn_on": object(), "turn_off": object()})
        )
        service.client.trigger_service = AsyncMock(return_value=())
        service.client.get_entity = AsyncMock(return_value=_entity("switch.miner", "on"))

        assert await service.set_entity_state("switch.miner", "on") is True
        service.client.trigger_service.assert_awaited_once_with(
            domain="switch", service="turn_on", entity_id="switch.miner"
        )


class TestEntityHistory:
    @pytest.mark.asyncio
    async def test_passes_utc_aware_bounds_and_maps_states(self):
        service = _service()
        service.client = MagicMock()
        entity = _entity("sensor.load", "100", "W")
        service.client.get_entity = AsyncMock(return_value=entity)

        now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
        history = History(
            states=(
                State(
                    entity_id="sensor.load",
                    state="120",
                    attributes={"unit_of_measurement": "W"},
                    last_changed=now,
                    last_updated=now,
                ),
                State(
                    entity_id="sensor.load",
                    state="100",
                    attributes={"unit_of_measurement": "W"},
                    last_changed=now - timedelta(hours=1),
                    last_updated=now - timedelta(hours=1),
                ),
            )
        )
        calls = {}

        async def histories(entities, start, end):
            calls.update(entities=entities, start=start, end=end)
            yield history

        service.client.get_entity_histories = histories

        rome = timezone(timedelta(hours=1))
        start = Timestamp(datetime(2026, 12, 7, 10, 0, tzinfo=rome))
        end = Timestamp(datetime(2026, 12, 7, 13, 0, tzinfo=rome))
        result = await service.get_entity_history("sensor.load", start, end)

        assert calls["entities"] == (entity,)
        assert calls["start"] == datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
        assert calls["end"] == datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
        assert [p.value for p in result.history] == ["100", "120"]
        assert result.history[0].unit == "W"
