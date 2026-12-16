"""Tests for the split power and mining status, and for the miner actions built on them."""

import uuid
from typing import Dict, List, Optional
from unittest.mock import MagicMock

import pytest

from edge_mining.application.services.miner_action_service import MinerActionService
from edge_mining.application.services.miner_status_reader import read_miner_status
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import MinerFeatureType, MinerStatus, MiningStatus, PowerStatus
from edge_mining.domain.miner.exceptions import MinerControllerConfigurationError
from edge_mining.domain.miner.ports import (
    MinerFeaturePort,
    MiningControlPort,
    MiningStatusMonitorPort,
    PowerControlPort,
    PowerStatusMonitorPort,
)

# --- Fakes ---


class FakePlug(PowerStatusMonitorPort, PowerControlPort):
    """A smart plug: power status and power control."""

    def __init__(self, powered: Optional[bool] = True, error: Optional[Exception] = None):
        self.powered = powered
        self.error = error
        self.calls: List[str] = []

    async def get_power_status(self) -> PowerStatus:
        self.calls.append("get_power_status")
        if self.error:
            raise self.error
        if self.powered is None:
            return PowerStatus.UNKNOWN
        return PowerStatus.ON if self.powered else PowerStatus.OFF

    async def power_on(self) -> bool:
        self.calls.append("power_on")
        self.powered = True
        return True

    async def power_off(self) -> bool:
        self.calls.append("power_off")
        self.powered = False
        return True


class FakeFirmware(MiningStatusMonitorPort, MiningControlPort):
    """A miner firmware: mining status and mining control."""

    def __init__(self, mining: MiningStatus = MiningStatus.MINING, error: Optional[Exception] = None):
        self.mining = mining
        self.error = error
        self.calls: List[str] = []

    async def get_mining_status(self) -> MiningStatus:
        self.calls.append("get_mining_status")
        if self.error:
            raise self.error
        return self.mining

    async def start_mining(self) -> bool:
        self.calls.append("start_mining")
        self.mining = MiningStatus.MINING
        return True

    async def stop_mining(self) -> bool:
        self.calls.append("stop_mining")
        self.mining = MiningStatus.PAUSED
        return True


class FakeAdapterService:
    """Resolves feature ports from a plain mapping."""

    def __init__(self, ports: Dict[MinerFeatureType, MinerFeaturePort]):
        self.ports = ports

    async def get_miner_feature_port(self, miner: Miner, feature_type: MinerFeatureType):
        return self.ports.get(feature_type)


def ports_for(plug: Optional[FakePlug] = None, firmware: Optional[FakeFirmware] = None):
    ports: Dict[MinerFeatureType, MinerFeaturePort] = {}
    if plug:
        ports[MinerFeatureType.POWER_STATUS_MONITORING] = plug
        ports[MinerFeatureType.POWER_CONTROL] = plug
    if firmware:
        ports[MinerFeatureType.MINING_STATUS_MONITORING] = firmware
        ports[MinerFeatureType.MINING_CONTROL] = firmware
    return ports


def make_service(ports) -> tuple:
    miner = Miner(id=uuid.uuid4(), name="S19", active=True)
    repo = MagicMock()
    repo.get_by_id.return_value = miner
    service = MinerActionService(adapter_service=FakeAdapterService(ports), miner_repo=repo)  # type: ignore[arg-type]
    return service, miner


# --- read_miner_status ---


class TestReadMinerStatus:
    @pytest.mark.asyncio
    async def test_plug_off_skips_firmware(self):
        plug, firmware = FakePlug(powered=False), FakeFirmware()
        reading = await read_miner_status(FakeAdapterService(ports_for(plug, firmware)), Miner(name="S19"))  # type: ignore[arg-type]
        assert reading.power == PowerStatus.OFF
        assert reading.mining == MiningStatus.UNKNOWN
        assert reading.status == MinerStatus.OFF
        assert firmware.calls == []

    @pytest.mark.asyncio
    async def test_powered_and_paused(self):
        reading = await read_miner_status(
            FakeAdapterService(ports_for(FakePlug(), FakeFirmware(MiningStatus.PAUSED))),  # type: ignore[arg-type]
            Miner(name="S19"),
        )
        assert reading.status == MinerStatus.PAUSED
        assert reading.power_status == PowerStatus.ON
        assert reading.mining_status == MiningStatus.PAUSED

    @pytest.mark.asyncio
    async def test_unreachable_firmware_does_not_hide_power(self):
        firmware = FakeFirmware(error=ConnectionError("timeout"))
        reading = await read_miner_status(
            FakeAdapterService(ports_for(FakePlug(), firmware)),  # type: ignore[arg-type]
            Miner(name="S19"),
        )
        assert reading.power == PowerStatus.ON
        assert reading.mining == MiningStatus.UNKNOWN
        assert reading.status == MinerStatus.UNKNOWN

    @pytest.mark.asyncio
    async def test_no_status_feature(self):
        reading = await read_miner_status(FakeAdapterService({}), Miner(name="S19"))  # type: ignore[arg-type]
        assert not reading.available
        assert reading.status == MinerStatus.UNKNOWN

    @pytest.mark.asyncio
    async def test_plug_only(self):
        reading = await read_miner_status(FakeAdapterService(ports_for(plug=FakePlug())), Miner(name="S19"))  # type: ignore[arg-type]
        assert reading.available
        assert reading.mining is None
        assert reading.status == MinerStatus.ON


# --- Actions ---


class TestMinerActions:
    @pytest.mark.asyncio
    async def test_start_powers_on_when_plug_is_off(self):
        plug, firmware = FakePlug(powered=False), FakeFirmware()
        service, miner = make_service(ports_for(plug, firmware))
        assert await service.start_miner(miner.id)
        assert "power_on" in plug.calls
        assert "start_mining" not in firmware.calls

    @pytest.mark.asyncio
    async def test_start_resumes_when_powered(self):
        plug, firmware = FakePlug(), FakeFirmware(MiningStatus.PAUSED)
        service, miner = make_service(ports_for(plug, firmware))
        assert await service.start_miner(miner.id)
        assert "start_mining" in firmware.calls
        assert "power_on" not in plug.calls

    @pytest.mark.asyncio
    async def test_start_with_plug_only(self):
        plug = FakePlug(powered=False)
        service, miner = make_service(ports_for(plug=plug))
        assert await service.start_miner(miner.id)
        assert "power_on" in plug.calls
        assert plug.powered is True

    @pytest.mark.asyncio
    async def test_stop_pauses_and_keeps_power(self):
        plug, firmware = FakePlug(), FakeFirmware()
        service, miner = make_service(ports_for(plug, firmware))
        assert await service.stop_miner(miner.id)
        assert "stop_mining" in firmware.calls
        assert "power_off" not in plug.calls

    @pytest.mark.asyncio
    async def test_stop_when_already_off(self):
        plug, firmware = FakePlug(powered=False), FakeFirmware()
        service, miner = make_service(ports_for(plug, firmware))
        assert await service.stop_miner(miner.id)
        assert "stop_mining" not in firmware.calls

    @pytest.mark.asyncio
    async def test_pause_and_resume(self):
        firmware = FakeFirmware()
        service, miner = make_service(ports_for(firmware=firmware))
        assert await service.pause_mining(miner.id)
        assert firmware.mining == MiningStatus.PAUSED
        assert await service.resume_mining(miner.id)
        assert firmware.mining == MiningStatus.MINING

    @pytest.mark.asyncio
    async def test_power_on_and_off(self):
        plug = FakePlug()
        service, miner = make_service(ports_for(plug=plug))
        assert await service.power_off_miner(miner.id)
        assert plug.powered is False
        assert await service.power_on_miner(miner.id)
        assert plug.powered is True

    @pytest.mark.asyncio
    async def test_pause_without_mining_control(self):
        service, miner = make_service(ports_for(plug=FakePlug()))
        with pytest.raises(MinerControllerConfigurationError):
            await service.pause_mining(miner.id)

    @pytest.mark.asyncio
    async def test_power_off_without_power_control(self):
        service, miner = make_service(ports_for(firmware=FakeFirmware()))
        with pytest.raises(MinerControllerConfigurationError):
            await service.power_off_miner(miner.id)

    @pytest.mark.asyncio
    async def test_get_miner_status_reports_both(self):
        service, miner = make_service(ports_for(FakePlug(), FakeFirmware(MiningStatus.PAUSED)))
        snapshot = await service.get_miner_status(miner.id)
        assert snapshot.status == MinerStatus.PAUSED
        assert snapshot.power_status == PowerStatus.ON
        assert snapshot.mining_status == MiningStatus.PAUSED
