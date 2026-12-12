"""Tests for pyasic miner discovery throttling in PyASICMinerController."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from edge_mining.adapters.domain.miner.controllers import pyasic as pyasic_controller
from edge_mining.adapters.domain.miner.controllers.pyasic import PyASICMinerController

GET_MINER = "edge_mining.adapters.domain.miner.controllers.pyasic.pyasic.get_miner"


@pytest.fixture
def controller():
    return PyASICMinerController(ip="192.0.2.10", logger=MagicMock())


@pytest.mark.asyncio
async def test_unreachable_miner_is_not_probed_again_within_retry_interval(controller):
    with patch(GET_MINER, new=AsyncMock(return_value=None)) as get_miner:
        assert await controller.get_power() is None
        assert await controller.get_hashrate() is None
        assert await controller.get_blocks_found() is None

    assert get_miner.await_count == 1


@pytest.mark.asyncio
async def test_unreachable_miner_is_probed_again_after_retry_interval(controller, monkeypatch):
    with patch(GET_MINER, new=AsyncMock(return_value=None)) as get_miner:
        await controller.get_power()

        monkeypatch.setattr(pyasic_controller, "MINER_DISCOVERY_RETRY_INTERVAL", 0.0)
        controller._next_discovery_at = 0.0
        await controller.get_power()

    assert get_miner.await_count == 2


@pytest.mark.asyncio
async def test_concurrent_calls_share_a_single_probe(controller):
    async def slow_unreachable(_ip):
        await asyncio.sleep(0.05)
        return None

    with patch(GET_MINER, new=AsyncMock(side_effect=slow_unreachable)) as get_miner:
        results = await asyncio.gather(*(controller.get_power() for _ in range(5)))

    assert results == [None] * 5
    assert get_miner.await_count == 1


@pytest.mark.asyncio
async def test_discovery_exception_is_throttled_like_a_missing_miner(controller):
    with patch(GET_MINER, new=AsyncMock(side_effect=OSError("unreachable"))) as get_miner:
        assert await controller.get_power() is None
        assert await controller.get_power() is None

    assert get_miner.await_count == 1
