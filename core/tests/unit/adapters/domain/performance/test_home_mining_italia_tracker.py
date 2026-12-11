"""Unit tests for the Home Mining Italia mining performance tracker adapter."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from edge_mining.adapters.domain.performance.trackers.home_mining_italia import (
    HomeMiningItaliaMiningPerformanceTracker,
    HomeMiningItaliaMiningPerformanceTrackerFactory,
)
from edge_mining.domain.performance.common import PayoutFrequency
from edge_mining.domain.performance.exceptions import (
    MiningPerformanceTrackerConfigurationError,
    MiningPoolUnreachableError,
)
from edge_mining.shared.adapter_configs.performance import (
    MiningPerformanceTrackerHomeMiningItaliaConfig,
    MiningPerformanceTrackerOceanConfig,
)

CLIENT = {
    "workersCount": 2,
    "workers": [
        {"name": "bitaxe", "sessionId": "a1", "hashRate": "1200000000000", "lastSeen": "2026-12-04T01:20:00.000Z"},
        {"name": "s19jpro", "sessionId": "b2", "hashRate": 100e12, "lastSeen": "2026-12-04T01:21:00.000Z"},
    ],
}


@pytest.fixture
def tracker() -> HomeMiningItaliaMiningPerformanceTracker:
    return HomeMiningItaliaMiningPerformanceTracker(
        config=MiningPerformanceTrackerHomeMiningItaliaConfig(bitcoin_address="bc1qtest")
    )


@pytest.mark.asyncio
async def test_pool_stats(tracker):
    """Hashrates are summed and averaged, and the workers are requested only once."""
    now = datetime.now(timezone.utc)
    chart = [
        {"label": (now - timedelta(days=2)).isoformat(), "data": "999000000000000"},
        {"label": (now - timedelta(hours=2)).isoformat(), "data": "72000000000000"},
        {"label": (now - timedelta(hours=1)).isoformat(), "data": "72000000000000"},
    ]
    responses = {"/api/client/bc1qtest": CLIENT, "/api/client/bc1qtest/chart": chart}
    with patch.object(tracker, "_get", AsyncMock(side_effect=lambda path: responses[path])) as get:
        stats = await tracker.get_pool_stats()

    assert get.await_count == 2
    assert stats.current_hashrate.unit == "TH/s"
    assert stats.current_hashrate.value == pytest.approx(101.2)
    assert stats.average_hashrate_24h.value == pytest.approx(1.0)
    assert [(w.worker_name, w.hashrate.value) for w in stats.workers] == [
        ("bitaxe", pytest.approx(1.2)),
        ("s19jpro", pytest.approx(100.0)),
    ]
    assert stats.workers[0].last_share_at == datetime(2026, 12, 4, 1, 20, tzinfo=timezone.utc)


@pytest.mark.asyncio
async def test_unreachable_pool(tracker):
    """An unreachable pool yields no data, and the failure is not cached."""
    with patch.object(tracker, "_get", AsyncMock(side_effect=MiningPoolUnreachableError("down"))):
        assert await tracker.get_current_hashrate(miner_ids=[]) is None
        assert await tracker.get_pool_stats() is None
        assert await tracker.get_worker_stats(miner_ids=[]) == []
    with patch.object(tracker, "_get", AsyncMock(return_value=CLIENT)):
        assert await tracker.get_current_hashrate(miner_ids=[]) is not None


@pytest.mark.asyncio
async def test_solo_payouts(tracker):
    """Solo mining is paid per block, and the pool exposes no rewards."""
    assert (await tracker.get_payout_schedule()).frequency == PayoutFrequency.PER_BLOCK
    assert await tracker.get_recent_rewards() == []


@pytest.mark.parametrize(
    "config",
    [
        None,
        MiningPerformanceTrackerOceanConfig(bitcoin_address="bc1qtest"),
        MiningPerformanceTrackerHomeMiningItaliaConfig(bitcoin_address=" "),
    ],
)
def test_factory_rejects_invalid_config(config):
    """The factory requires its own configuration type and a Bitcoin address."""
    with pytest.raises(MiningPerformanceTrackerConfigurationError):
        HomeMiningItaliaMiningPerformanceTrackerFactory().create(config, None, None)
