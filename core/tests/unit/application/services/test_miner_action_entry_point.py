"""Tests for the single entry point of miner actions, the optimizer delegation and the action notifications."""

import asyncio
import uuid
from typing import List, Optional
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from edge_mining.adapters.domain.miner.fast_api.router import _run_miner_action
from edge_mining.application.services.miner_action_notifications import (
    MinerActionNotificationHandler,
    format_action_notification,
)
from edge_mining.application.services.miner_action_service import MinerActionService
from edge_mining.application.services.optimization_service import OptimizationService
from edge_mining.domain.common import DomainEvent
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import (
    ActionOriginType,
    MinerAction,
    MinerActionStep,
    MinerStatus,
    MiningStatus,
)
from edge_mining.domain.miner.events import MinerActionCompletedEvent, MinerStateChangedEvent
from edge_mining.domain.miner.exceptions import MinerBusyError, MinerNotActiveError
from edge_mining.domain.miner.value_objects import ActionOrigin, MinerActionRequest, MinerActionResult
from edge_mining.domain.optimization_unit.aggregate_roots import EnergyOptimizationUnit
from edge_mining.domain.policy.aggregate_roots import OptimizationPolicy
from edge_mining.domain.policy.common import MiningDecision
from tests.unit.application.services.test_miner_status_actions import (
    FakeAdapterService,
    FakeFirmware,
    FakePlug,
    ports_for,
)

# --- Fakes ---


class RecordingEventBus:
    """Keeps the published events."""

    def __init__(self) -> None:
        self.events: List[DomainEvent] = []

    async def publish(self, event: DomainEvent) -> None:
        self.events.append(event)

    def subscribe(self, event_type, handler, blocking: bool = True) -> None:
        pass

    def of(self, event_type):
        return [e for e in self.events if isinstance(e, event_type)]


class FailingFirmware(FakeFirmware):
    """A firmware that cannot start mining."""

    def __init__(self, error: Optional[Exception] = None):
        super().__init__(MiningStatus.PAUSED)
        self.start_error = error

    async def start_mining(self) -> bool:
        self.calls.append("start_mining")
        if self.start_error:
            raise self.start_error
        return False


def make_service(ports, active: bool = True):
    miner = Miner(id=uuid.uuid4(), name="S19", active=active)
    repo = MagicMock()
    repo.get_by_id.return_value = miner
    bus = RecordingEventBus()
    service = MinerActionService(adapter_service=FakeAdapterService(ports), miner_repo=repo, event_bus=bus)  # type: ignore[arg-type]
    return service, miner, bus


def request(miner: Miner, action: MinerAction, origin: Optional[ActionOrigin] = None) -> MinerActionRequest:
    return MinerActionRequest(miner_id=miner.id, action=action, origin=origin or ActionOrigin.manual())


# --- execute ---


class TestExecute:
    @pytest.mark.asyncio
    async def test_result_and_events(self):
        plug, firmware = FakePlug(), FakeFirmware(MiningStatus.PAUSED)
        service, miner, bus = make_service(ports_for(plug, firmware))

        result = await service.execute(request(miner, MinerAction.START))

        assert result.success
        assert result.steps == (MinerActionStep.START_MINING,)
        assert result.old_status == MinerStatus.PAUSED
        assert result.new_status == MinerStatus.ON  # read from the controllers after the action
        [completed] = bus.of(MinerActionCompletedEvent)
        assert completed.action == MinerAction.START
        assert completed.origin.type == ActionOriginType.MANUAL
        assert completed.success
        [changed] = bus.of(MinerStateChangedEvent)
        assert (changed.old_status, changed.new_status) == (MinerStatus.PAUSED, MinerStatus.ON)

    @pytest.mark.asyncio
    async def test_start_falls_back_to_power_on(self):
        plug, firmware = FakePlug(powered=None), FailingFirmware()
        service, miner, _ = make_service(ports_for(plug, firmware))

        result = await service.execute(request(miner, MinerAction.START))

        assert result.success
        assert result.steps == (MinerActionStep.START_MINING, MinerActionStep.POWER_ON)
        assert "power_on" in plug.calls

    @pytest.mark.asyncio
    async def test_step_error_moves_to_next_step(self):
        plug, firmware = FakePlug(powered=None), FailingFirmware(error=RuntimeError("unreachable"))
        service, miner, _ = make_service(ports_for(plug, firmware))

        result = await service.execute(request(miner, MinerAction.START))

        assert result.success
        assert result.error is None
        assert "power_on" in plug.calls

    @pytest.mark.asyncio
    async def test_failure_is_reported(self):
        firmware = FailingFirmware()
        service, miner, bus = make_service(ports_for(firmware=firmware))

        result = await service.execute(request(miner, MinerAction.START))

        assert not result.success
        assert result.error
        [completed] = bus.of(MinerActionCompletedEvent)
        assert not completed.success
        assert bus.of(MinerStateChangedEvent) == []

    @pytest.mark.asyncio
    async def test_noop_when_already_in_requested_state(self):
        plug, firmware = FakePlug(), FakeFirmware(MiningStatus.MINING)
        service, miner, bus = make_service(ports_for(plug, firmware))

        result = await service.execute(request(miner, MinerAction.START))

        assert result.success
        assert result.skipped
        assert result.steps == ()
        assert "start_mining" not in firmware.calls
        assert bus.of(MinerActionCompletedEvent)[0].skipped_reason
        assert bus.of(MinerStateChangedEvent) == []

    @pytest.mark.asyncio
    async def test_inactive_miner(self):
        service, miner, _ = make_service(ports_for(plug=FakePlug()), active=False)
        with pytest.raises(MinerNotActiveError):
            await service.execute(request(miner, MinerAction.POWER_OFF))

    @pytest.mark.asyncio
    async def test_concurrent_action_is_rejected(self):
        release = asyncio.Event()

        class SlowPlug(FakePlug):
            async def power_off(self) -> bool:
                await release.wait()
                return await super().power_off()

        service, miner, _ = make_service(ports_for(plug=SlowPlug()))

        first = asyncio.create_task(service.execute(request(miner, MinerAction.POWER_OFF)))
        await asyncio.sleep(0)  # let the first action start
        with pytest.raises(MinerBusyError):
            await service.execute(request(miner, MinerAction.POWER_ON))

        release.set()
        assert (await first).success
        # Once done, the miner accepts actions again.
        assert (await service.execute(request(miner, MinerAction.POWER_ON))).success


# --- Optimizer delegation ---


def make_optimizer(action_service):
    return OptimizationService(
        optimization_unit_repo=MagicMock(),
        energy_source_repo=MagicMock(),
        policy_repo=MagicMock(),
        miner_repo=MagicMock(),
        home_loads_repo=MagicMock(),
        adapter_service=AsyncMock(),
        sun_factory=MagicMock(),
        miner_action_service=action_service,
    )


class TestOptimizerDelegation:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "decision, action",
        [(MiningDecision.START_MINING, MinerAction.START), (MiningDecision.STOP_MINING, MinerAction.STOP)],
    )
    async def test_decision_becomes_request(self, decision, action):
        action_service = AsyncMock()
        miner = Miner(id=uuid.uuid4(), name="S19")
        unit = EnergyOptimizationUnit(name="Garage")
        policy = OptimizationPolicy(name="Solar")

        await make_optimizer(action_service)._execute_miner_decision(miner, decision, unit, policy)

        [call] = action_service.execute.await_args_list
        sent: MinerActionRequest = call.args[0]
        assert sent.miner_id == miner.id
        assert sent.action == action
        assert sent.origin.type == ActionOriginType.OPTIMIZATION
        assert sent.origin.optimization_unit_id == unit.id
        assert sent.origin.policy_name == "Solar"

    @pytest.mark.asyncio
    async def test_maintain_does_nothing(self):
        action_service = AsyncMock()
        await make_optimizer(action_service)._execute_miner_decision(
            Miner(name="S19"), MiningDecision.MAINTAIN_STATE, EnergyOptimizationUnit(), OptimizationPolicy()
        )
        action_service.execute.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_busy_miner_is_skipped(self):
        action_service = AsyncMock()
        action_service.execute.side_effect = MinerBusyError("busy")
        # No error: the miner is skipped until the next run.
        await make_optimizer(action_service)._execute_miner_decision(
            Miner(name="S19"), MiningDecision.START_MINING, EnergyOptimizationUnit(), OptimizationPolicy()
        )


# --- Notifications ---


def completed_event(miner_id, origin: ActionOrigin, success: bool = True, skipped: Optional[str] = None):
    return MinerActionCompletedEvent(
        miner_id=miner_id,
        miner_name="S19",
        action=MinerAction.START,
        origin=origin,
        success=success,
        steps=() if skipped else (MinerActionStep.POWER_ON,),
        skipped_reason=skipped,
        error=None if success else "power_on reported failure",
        old_status=MinerStatus.OFF,
        new_status=MinerStatus.ON if success else MinerStatus.OFF,
    )


class TestNotifications:
    def _handler(self, units):
        notifier = AsyncMock()
        notifier.send_notification.return_value = True
        adapter_service = AsyncMock()
        adapter_service.get_notifiers.return_value = [notifier]
        repo = MagicMock()
        repo.get_all.return_value = units
        repo.get_by_id.side_effect = lambda unit_id: next((u for u in units if u.id == unit_id), None)
        return MinerActionNotificationHandler(adapter_service, repo), adapter_service, notifier

    @pytest.mark.asyncio
    async def test_manual_action_notifies_every_unit_of_the_miner(self):
        miner_id = uuid.uuid4()
        n1, n2, n3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        units = [
            EnergyOptimizationUnit(name="A", target_miner_ids=[miner_id], notifier_ids=[n1, n2]),
            EnergyOptimizationUnit(name="B", target_miner_ids=[miner_id], notifier_ids=[n2]),
            EnergyOptimizationUnit(name="C", target_miner_ids=[uuid.uuid4()], notifier_ids=[n3]),
        ]
        handler, adapter_service, notifier = self._handler(units)

        await handler.on_miner_action_completed(completed_event(miner_id, ActionOrigin.manual()))

        adapter_service.get_notifiers.assert_awaited_once_with([n1, n2])
        notifier.send_notification.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_automatic_action_notifies_the_deciding_unit(self):
        miner_id = uuid.uuid4()
        n1, n2 = uuid.uuid4(), uuid.uuid4()
        deciding = EnergyOptimizationUnit(name="A", target_miner_ids=[miner_id], notifier_ids=[n1])
        other = EnergyOptimizationUnit(name="B", target_miner_ids=[miner_id], notifier_ids=[n2])
        handler, adapter_service, _ = self._handler([deciding, other])
        origin = ActionOrigin.optimization(deciding.id, deciding.name, policy_name="Solar")

        await handler.on_miner_action_completed(completed_event(miner_id, origin))

        adapter_service.get_notifiers.assert_awaited_once_with([n1])

    @pytest.mark.asyncio
    async def test_skipped_action_is_not_notified(self):
        miner_id = uuid.uuid4()
        unit = EnergyOptimizationUnit(target_miner_ids=[miner_id], notifier_ids=[uuid.uuid4()])
        handler, adapter_service, _ = self._handler([unit])

        await handler.on_miner_action_completed(
            completed_event(miner_id, ActionOrigin.manual(), skipped="the miner is already mining")
        )

        adapter_service.get_notifiers.assert_not_awaited()

    def test_messages_are_the_same_for_every_origin(self):
        miner_id = uuid.uuid4()
        manual_title, manual = format_action_notification(completed_event(miner_id, ActionOrigin.manual()))
        auto_title, auto = format_action_notification(
            completed_event(miner_id, ActionOrigin.optimization(uuid.uuid4(), "Garage", policy_name="Solar"))
        )
        assert manual_title == auto_title == "Miner start done: S19"
        assert manual.endswith("Requested manually.")
        assert auto.endswith("Decided by optimization unit 'Garage' (policy 'Solar').")

    def test_failure_message(self):
        title, message = format_action_notification(completed_event(uuid.uuid4(), ActionOrigin.manual(), success=False))
        assert title == "Miner start failed: S19"
        assert "power_on reported failure" in message


# --- API ---


class TestApi:
    @pytest.mark.asyncio
    async def test_busy_miner_answers_409(self):
        actions = MagicMock()
        actions.execute = AsyncMock(side_effect=MinerBusyError("Another action is in progress on miner S19."))

        with pytest.raises(HTTPException) as error:
            await _run_miner_action(uuid.uuid4(), MinerAction.START, "Failed", actions, MagicMock())
        assert error.value.status_code == 409

    @pytest.mark.asyncio
    async def test_failed_action_answers_with_its_reason(self):
        miner_id = uuid.uuid4()
        actions = MagicMock()
        actions.execute = AsyncMock(
            return_value=MinerActionResult(
                miner_id=miner_id,
                action=MinerAction.START,
                origin=ActionOrigin.manual(),
                success=False,
                error="Action aborted by hook 'Fan': step 1 failed",
            )
        )

        with pytest.raises(HTTPException) as error:
            await _run_miner_action(miner_id, MinerAction.START, "Failed to start miner", actions, MagicMock())
        assert error.value.status_code == 500
        assert error.value.detail == "Failed to start miner: Action aborted by hook 'Fan': step 1 failed"
