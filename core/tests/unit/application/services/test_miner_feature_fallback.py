"""Tests for the fallback between controllers that provide the same miner feature."""

import uuid
from typing import List, Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from edge_mining.application.services.adapter_service import AdapterService
from edge_mining.application.services.miner_feature_fallback import (
    FeatureCandidate,
    build_fallback_port,
    is_no_answer,
)
from edge_mining.domain.common import Watts
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import MinerFeatureType, MinerStatus, MiningStatus, PowerStatus
from edge_mining.domain.miner.ports import (
    HashboardMonitorPort,
    MiningControlPort,
    PowerMonitorPort,
    MiningStatusMonitorPort,
)
from edge_mining.domain.miner.value_objects import HashboardSnapshot, MinerFeature

# --- Fake controller adapters ---


class FakeStatusPower(MiningStatusMonitorPort, PowerMonitorPort, MiningControlPort):
    """A controller with mining status, power and mining control."""

    def __init__(
        self,
        status: MiningStatus = MiningStatus.MINING,
        power: Optional[float] = 1000.0,
        started: bool = True,
        error: Optional[Exception] = None,
    ):
        self.status, self.power, self.started, self.error = status, power, started, error
        self.calls: List[str] = []

    def _maybe_raise(self, name: str) -> None:
        self.calls.append(name)
        if self.error:
            raise self.error

    async def get_mining_status(self) -> MiningStatus:
        self._maybe_raise("get_mining_status")
        return self.status

    async def get_power(self) -> Optional[Watts]:
        self._maybe_raise("get_power")
        return Watts(self.power) if self.power is not None else None

    async def start_mining(self) -> bool:
        self._maybe_raise("start_mining")
        return self.started

    async def stop_mining(self) -> bool:
        self._maybe_raise("stop_mining")
        return self.started


class FakeHashboards(HashboardMonitorPort):
    """A controller that reads the hashboards."""

    def __init__(self, boards: List[HashboardSnapshot]):
        self.boards = boards

    async def get_hashboards(self) -> List[HashboardSnapshot]:
        return self.boards


def candidates(*adapters) -> List[FeatureCandidate]:
    return [FeatureCandidate(controller_id=uuid.uuid4(), adapter=a) for a in adapters]


# --- is_no_answer ---


class TestIsNoAnswer:
    @pytest.mark.parametrize(
        "value", [None, False, MinerStatus.UNKNOWN, PowerStatus.UNKNOWN, MiningStatus.UNKNOWN, [], ()]
    )
    def test_no_answer(self, value):
        assert is_no_answer(value)

    @pytest.mark.parametrize(
        "value", [True, 0, 0.0, MinerStatus.OFF, MinerStatus.ERROR, PowerStatus.OFF, MiningStatus.PAUSED, [1], Watts(0)]
    )
    def test_answer(self, value):
        assert not is_no_answer(value)


# --- build_fallback_port ---


class TestBuildFallbackPort:
    def test_no_candidates_gives_none(self):
        assert build_fallback_port(MinerFeatureType.MINING_STATUS_MONITORING, [], "S19") is None

    def test_single_candidate_is_returned_unchanged(self):
        adapter = FakeStatusPower()
        port = build_fallback_port(MinerFeatureType.MINING_STATUS_MONITORING, candidates(adapter), "S19")
        assert port is adapter

    def test_several_candidates_keep_the_port_type(self):
        port = build_fallback_port(
            MinerFeatureType.MINING_STATUS_MONITORING, candidates(FakeStatusPower(), FakeStatusPower()), "S19"
        )
        assert isinstance(port, MiningStatusMonitorPort)
        assert MinerFeatureType.MINING_STATUS_MONITORING in port.__class__.get_supported_features()

    @pytest.mark.asyncio
    async def test_first_answer_wins(self):
        first, second = FakeStatusPower(power=1200), FakeStatusPower(power=900)
        port = build_fallback_port(MinerFeatureType.POWER_MONITORING, candidates(first, second), "S19")

        assert await port.get_power() == 1200
        assert second.calls == []

    @pytest.mark.asyncio
    async def test_error_falls_back_to_next(self):
        logger = MagicMock()
        first = FakeStatusPower(error=ConnectionError("unreachable"))
        second = FakeStatusPower(status=MiningStatus.PAUSED)
        port = build_fallback_port(MinerFeatureType.MINING_STATUS_MONITORING, candidates(first, second), "S19", logger)

        assert await port.get_mining_status() == MiningStatus.PAUSED
        assert first.calls == ["get_mining_status"] and second.calls == ["get_mining_status"]
        assert any("fallback controller" in str(c) for c in logger.warning.call_args_list)

    @pytest.mark.asyncio
    async def test_unknown_status_falls_back_to_next(self):
        first, second = FakeStatusPower(status=MiningStatus.UNKNOWN), FakeStatusPower(status=MiningStatus.MINING)
        port = build_fallback_port(MinerFeatureType.MINING_STATUS_MONITORING, candidates(first, second), "S19")

        assert await port.get_mining_status() == MiningStatus.MINING

    @pytest.mark.asyncio
    async def test_failed_control_action_falls_back_to_next(self):
        first, second = FakeStatusPower(started=False), FakeStatusPower(started=True)
        port = build_fallback_port(MinerFeatureType.MINING_CONTROL, candidates(first, second), "S19")

        assert await port.start_mining() is True
        assert second.calls == ["start_mining"]

    @pytest.mark.asyncio
    async def test_empty_list_falls_back_to_next(self):
        board = HashboardSnapshot(index=0)
        port = build_fallback_port(
            MinerFeatureType.HASHBOARD_MONITORING, candidates(FakeHashboards([]), FakeHashboards([board])), "S19"
        )

        assert await port.get_hashboards() == [board]

    @pytest.mark.asyncio
    async def test_all_without_answer_returns_first_answer(self):
        first = FakeStatusPower(error=ConnectionError("unreachable"))
        second, third = FakeStatusPower(power=None), FakeStatusPower(power=None)
        port = build_fallback_port(MinerFeatureType.POWER_MONITORING, candidates(first, second, third), "S19")

        assert await port.get_power() is None
        assert third.calls == ["get_power"]

    @pytest.mark.asyncio
    async def test_all_raising_raises_the_first_error(self):
        first = FakeStatusPower(error=ConnectionError("first"))
        second = FakeStatusPower(error=TimeoutError("second"))
        port = build_fallback_port(MinerFeatureType.MINING_STATUS_MONITORING, candidates(first, second), "S19")

        with pytest.raises(ConnectionError, match="first"):
            await port.get_mining_status()


# --- Miner.get_enabled_features ---


class TestGetEnabledFeatures:
    def test_enabled_features_by_priority(self):
        low, high, off = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        miner = Miner(
            name="S19",
            features=[
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, low, priority=10),
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, off, priority=90, enabled=False),
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, high, priority=80),
                MinerFeature(MinerFeatureType.POWER_MONITORING, high, priority=99),
            ],
        )

        enabled = miner.get_enabled_features(MinerFeatureType.MINING_STATUS_MONITORING)

        assert [f.controller_id for f in enabled] == [high, low]
        assert enabled[0] == miner.get_active_feature(MinerFeatureType.MINING_STATUS_MONITORING)

    def test_ties_keep_the_same_first_feature_as_get_active_feature(self):
        first, second = uuid.uuid4(), uuid.uuid4()
        miner = Miner(
            name="S19",
            features=[
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, first, priority=50),
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, second, priority=50),
            ],
        )

        enabled = miner.get_enabled_features(MinerFeatureType.MINING_STATUS_MONITORING)

        assert enabled[0] == miner.get_active_feature(MinerFeatureType.MINING_STATUS_MONITORING)


# --- AdapterService.get_miner_feature_port ---


@pytest.fixture
def adapter_service() -> AdapterService:
    repos = {
        name: MagicMock()
        for name in (
            "energy_monitor_repo",
            "miner_controller_repo",
            "miner_repo",
            "notifier_repo",
            "forecast_provider_repo",
            "mining_performance_tracker_repo",
            "energy_load_forecast_provider_repo",
            "energy_load_history_provider_repo",
            "home_load_history_repo",
            "external_service_repo",
            "event_bus",
        )
    }
    service = AdapterService(**repos, logger=MagicMock())
    service.sync_miner_features = AsyncMock(return_value=False)
    return service


class TestGetMinerFeaturePort:
    @pytest.mark.asyncio
    async def test_single_controller_returns_its_adapter(self, adapter_service):
        controller = uuid.uuid4()
        adapter = FakeStatusPower()
        adapter_service.get_miner_controller_adapter = AsyncMock(return_value=adapter)
        miner = Miner(name="S19", features=[MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, controller)])

        assert await adapter_service.get_miner_feature_port(miner, MinerFeatureType.MINING_STATUS_MONITORING) is adapter

    @pytest.mark.asyncio
    async def test_several_controllers_fall_back_in_priority_order(self, adapter_service):
        primary, backup = uuid.uuid4(), uuid.uuid4()
        adapters = {
            primary: FakeStatusPower(error=ConnectionError("unreachable")),
            backup: FakeStatusPower(status=MiningStatus.PAUSED),
        }
        adapter_service.get_miner_controller_adapter = AsyncMock(side_effect=lambda _m, cid: adapters[cid])
        miner = Miner(
            name="S19",
            features=[
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, backup, priority=40),
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, primary, priority=60),
            ],
        )

        port = await adapter_service.get_miner_feature_port(miner, MinerFeatureType.MINING_STATUS_MONITORING)

        assert isinstance(port, MiningStatusMonitorPort)
        assert [c.controller_id for c in port.candidates] == [primary, backup]
        assert await port.get_mining_status() == MiningStatus.PAUSED

    @pytest.mark.asyncio
    async def test_unavailable_or_unsupporting_controllers_are_skipped(self, adapter_service):
        missing, unsupporting, working = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        working_adapter = FakeStatusPower()
        adapters = {missing: None, unsupporting: FakeHashboards([]), working: working_adapter}
        adapter_service.get_miner_controller_adapter = AsyncMock(side_effect=lambda _m, cid: adapters[cid])
        miner = Miner(
            name="S19",
            features=[
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, missing, priority=90),
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, unsupporting, priority=80),
                MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, working, priority=10),
            ],
        )

        port = await adapter_service.get_miner_feature_port(miner, MinerFeatureType.MINING_STATUS_MONITORING)

        assert port is working_adapter

    @pytest.mark.asyncio
    async def test_disabled_features_are_not_used(self, adapter_service):
        adapter_service.get_miner_controller_adapter = AsyncMock(return_value=FakeStatusPower())
        miner = Miner(
            name="S19",
            features=[MinerFeature(MinerFeatureType.MINING_STATUS_MONITORING, uuid.uuid4(), enabled=False)],
        )

        assert await adapter_service.get_miner_feature_port(miner, MinerFeatureType.MINING_STATUS_MONITORING) is None
        adapter_service.sync_miner_features.assert_awaited_once()
