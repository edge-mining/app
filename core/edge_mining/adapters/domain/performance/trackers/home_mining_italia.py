"""
Home Mining Italia adapter (Implementation of Port) that fetches mining
performance data from the Home Mining Italia solo pool public REST API.

Reference: https://solo.homeminingitalia.org
The pool runs public-pool and identifies users by their Bitcoin address; no API
token is required. Being a solo pool, blocks are paid in full directly to the
miner's address: there is no balance held by the pool nor a list of payouts.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from edge_mining.adapters.domain.performance.trackers._base import (
    CachedRateLimitedTrackerBase,
)
from edge_mining.adapters.domain.performance.trackers.ocean import (
    _hashrate_from_hs,
    _parse_retry_after,
    _parse_timestamp,
)
from edge_mining.domain.common import EntityId
from edge_mining.domain.miner.value_objects import HashRate
from edge_mining.domain.performance.common import PayoutFrequency
from edge_mining.domain.performance.exceptions import (
    MiningPerformanceTrackerConfigurationError,
    MiningPoolRateLimitedError,
    MiningPoolResponseError,
    MiningPoolUnreachableError,
)
from edge_mining.domain.performance.ports import MiningPerformanceTrackerPort
from edge_mining.domain.performance.value_objects import (
    MiningReward,
    PayoutSchedule,
    PoolStats,
    PoolWorkerStats,
)
from edge_mining.shared.adapter_configs.performance import (
    MiningPerformanceTrackerHomeMiningItaliaConfig,
)
from edge_mining.shared.external_services.ports import ExternalServicePort
from edge_mining.shared.interfaces.config import Configuration
from edge_mining.shared.interfaces.factories import (
    MiningPerformanceTrackerAdapterFactory,
)
from edge_mining.shared.logging.port import LoggerPort

# The hashrate chart has one point every 10 minutes; offline periods have no points.
_CHART_POINTS_PER_DAY = 24 * 6


class HomeMiningItaliaMiningPerformanceTracker(CachedRateLimitedTrackerBase, MiningPerformanceTrackerPort):
    """Adapter that talks to the Home Mining Italia public REST API."""

    TTL_MAP = {
        "client": 60,
        "chart": 600,
    }

    def __init__(
        self,
        config: MiningPerformanceTrackerHomeMiningItaliaConfig,
        logger: Optional[LoggerPort] = None,
    ):
        super().__init__(logger=logger)
        self._config = config
        self._logger = logger

    async def _get(self, path: str) -> Any:
        """Perform an HTTP GET, raising domain exceptions on transport or response errors."""
        import aiohttp

        url = f"{self._config.api_base_url.rstrip('/')}{path}"
        timeout = aiohttp.ClientTimeout(total=self._config.request_timeout_seconds)

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as response:
                    if response.status == 429:
                        raise MiningPoolRateLimitedError(
                            f"Home Mining Italia API rate-limited ({path})",
                            retry_after=_parse_retry_after(response.headers.get("Retry-After")),
                        )
                    if response.status >= 500:
                        raise MiningPoolUnreachableError(
                            f"Home Mining Italia API returned status {response.status} for {path}"
                        )
                    if response.status >= 400:
                        raise MiningPoolResponseError(f"Home Mining Italia API HTTP {response.status} for {path}")
                    try:
                        return await response.json(content_type=None)
                    except ValueError as exc:
                        raise MiningPoolResponseError(
                            f"Home Mining Italia API returned non-JSON body for {path}: {exc}"
                        ) from exc
        except (asyncio.TimeoutError, aiohttp.ClientError) as exc:
            raise MiningPoolUnreachableError(f"Home Mining Italia API unreachable ({path}): {exc}") from exc

    async def _get_workers(self) -> Optional[List[Dict[str, Any]]]:
        """Return the connected workers of the address, or None if the pool is unreachable."""
        path = f"/api/client/{self._config.bitcoin_address.strip()}"
        try:
            data = await self._cached_call("client", lambda: self._get(path))
        except MiningPoolUnreachableError as exc:
            if self._logger:
                self._logger.warning(f"Home Mining Italia: cannot fetch workers: {exc}")
            return None

        workers = data.get("workers") if isinstance(data, dict) else None
        if not isinstance(workers, list):
            raise MiningPoolResponseError(f"Home Mining Italia API returned unexpected payload for {path}")
        return workers

    async def _get_average_hashrate_24h(self) -> Optional[HashRate]:
        """Average the hashrate chart of the address over the last 24 hours."""
        path = f"/api/client/{self._config.bitcoin_address.strip()}/chart"
        try:
            points = await self._cached_call("chart", lambda: self._get(path))
        except MiningPoolUnreachableError as exc:
            if self._logger:
                self._logger.warning(f"Home Mining Italia: cannot fetch hashrate chart: {exc}")
            return None

        since = datetime.now(timezone.utc) - timedelta(days=1)
        total = 0.0
        for point in points:
            timestamp = _parse_timestamp(point.get("label"))
            if timestamp and timestamp >= since:
                total += float(point.get("data") or 0)
        return _hashrate_from_hs(total / _CHART_POINTS_PER_DAY)

    async def get_current_hashrate(self, miner_ids: List[EntityId]) -> Optional[HashRate]:
        """Return the total hashrate of the workers connected with the address."""
        workers = await self._get_workers()
        if workers is None:
            return None
        return _hashrate_from_hs(sum(float(worker.get("hashRate") or 0) for worker in workers))

    async def get_recent_rewards(self, miner_id: Optional[EntityId] = None, limit: int = 10) -> List[MiningReward]:
        """The pool does not expose rewards: solo blocks are paid directly to the address."""
        return []

    async def get_pool_stats(self) -> Optional[PoolStats]:
        """Return the hashrate of the address and the statistics of its workers."""
        current_hashrate = await self.get_current_hashrate(miner_ids=[])
        if current_hashrate is None:
            return None
        return PoolStats(
            current_hashrate=current_hashrate,
            average_hashrate_24h=await self._get_average_hashrate_24h(),
            workers=await self.get_worker_stats(miner_ids=[]),
        )

    async def get_worker_stats(self, miner_ids: List[EntityId]) -> List[PoolWorkerStats]:
        """Return the statistics of the workers connected with the address."""
        return [
            PoolWorkerStats(
                worker_name=str(worker.get("name") or worker.get("sessionId") or "worker"),
                hashrate=_hashrate_from_hs(worker.get("hashRate")),
                last_share_at=_parse_timestamp(worker.get("lastSeen")),
            )
            for worker in await self._get_workers() or []
        ]

    async def get_payout_schedule(self) -> Optional[PayoutSchedule]:
        """Solo mining pays out only when the miner finds a block."""
        return PayoutSchedule(frequency=PayoutFrequency.PER_BLOCK)


class HomeMiningItaliaMiningPerformanceTrackerFactory(MiningPerformanceTrackerAdapterFactory):
    """Factory for the Home Mining Italia mining performance tracker adapter."""

    def create(
        self,
        config: Optional[Configuration],
        logger: Optional[LoggerPort],
        external_service: Optional[ExternalServicePort],
    ) -> MiningPerformanceTrackerPort:
        if not isinstance(config, MiningPerformanceTrackerHomeMiningItaliaConfig):
            raise MiningPerformanceTrackerConfigurationError(
                "Invalid configuration type for Home Mining Italia mining performance tracker. "
                "Expected MiningPerformanceTrackerHomeMiningItaliaConfig."
            )
        if not config.bitcoin_address or not config.bitcoin_address.strip():
            raise MiningPerformanceTrackerConfigurationError(
                "Home Mining Italia mining performance tracker requires a non-empty bitcoin_address."
            )
        return HomeMiningItaliaMiningPerformanceTracker(config=config, logger=logger)
