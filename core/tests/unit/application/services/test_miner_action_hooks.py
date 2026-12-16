"""Tests for the hooks run before and after the actions on miners."""

import asyncio
import uuid
from typing import Dict, List, Optional

import pytest

from edge_mining.adapters.domain.automation.repositories import InMemoryMinerActionHookRepository
from edge_mining.application.events.common import ConfigurationAction, ConfigurationUpdatedEventType
from edge_mining.application.events.configuration_events import ConfigurationUpdatedEvent
from edge_mining.application.services.miner_action_hook_service import MinerActionHookService
from edge_mining.application.services.miner_action_service import MinerActionService
from edge_mining.domain.automation.aggregate_roots import MinerActionHook
from edge_mining.domain.automation.common import (
    ComparisonOperator,
    FailurePolicy,
    FeatureCommand,
    HookOriginFilter,
    HookPhase,
    HookReading,
    HookStepType,
    StepOutcomeStatus,
)
from edge_mining.domain.automation.events import MinerActionHookExecutedEvent
from edge_mining.domain.automation.exceptions import InvalidMinerActionHookError
from edge_mining.domain.automation.value_objects import HookStep, HookTrigger
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import MinerAction, MinerFeatureType, MiningStatus, PowerStatus
from edge_mining.domain.miner.events import MinerActionCompletedEvent
from edge_mining.domain.miner.ports import ExternalFanControlPort, MinerFeaturePort, OutletTemperatureMonitorPort
from edge_mining.domain.miner.value_objects import ActionOrigin, MinerActionRequest, MinerFeature, Temperature
from tests.unit.application.services.test_miner_status_actions import FakeFirmware, FakePlug, ports_for

# --- Fakes ---


class FakeFan(ExternalFanControlPort):
    def __init__(self, works: bool = True):
        self.works = works
        self.calls: List[str] = []

    async def turn_on_external_fan(self) -> bool:
        self.calls.append("on")
        return self.works

    async def turn_off_external_fan(self) -> bool:
        self.calls.append("off")
        return self.works

    async def get_external_fan_status(self) -> PowerStatus:
        return PowerStatus.UNKNOWN

    async def set_external_fan_speed(self, speed_percent: float) -> bool:
        self.calls.append(f"speed {speed_percent:g}")
        return self.works


class FakeOutletSensor(OutletTemperatureMonitorPort):
    def __init__(self, readings: List[float]):
        self.readings = list(readings)

    async def get_outlet_temperature(self) -> Optional[Temperature]:
        value = self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]
        return Temperature(value=value)


class FakeNotifier:
    def __init__(self):
        self.sent: List[tuple] = []

    async def send_notification(self, title: str, message: str) -> bool:
        self.sent.append((title, message))
        return True


class FakeAdapterService:
    """Resolves the feature ports of each miner from a mapping."""

    def __init__(self, ports: Dict[uuid.UUID, Dict[MinerFeatureType, MinerFeaturePort]], notifiers=None):
        self.ports = ports
        self.notifiers = notifiers or {}

    async def get_miner_feature_port(self, miner: Miner, feature_type: MinerFeatureType):
        return self.ports.get(miner.id, {}).get(feature_type)

    async def get_notifier(self, notifier_id):
        return self.notifiers.get(notifier_id)


class FakeMinerRepo:
    def __init__(self, *miners: Miner):
        self.miners = {m.id: m for m in miners}

    def get_by_id(self, miner_id):
        return self.miners.get(miner_id)

    def get_all(self):
        return list(self.miners.values())


class FakeEventBus:
    def __init__(self):
        self.events: List[object] = []

    async def publish(self, event) -> None:
        self.events.append(event)

    def subscribe(self, event_type, handler, blocking=True) -> None:
        pass

    def reports(self):
        return [e.report for e in self.events if isinstance(e, MinerActionHookExecutedEvent)]


class FakeSleep:
    """Records the waits instead of waiting; can block to keep steps pending."""

    def __init__(self, block: bool = False):
        self.waits: List[float] = []
        self.block = block

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)
        if self.block:
            await asyncio.Event().wait()


FAN_CONTROLLER = uuid.uuid4()


def make_miner(name: str = "S19") -> Miner:
    return Miner(
        id=uuid.uuid4(),
        name=name,
        active=True,
        features=[MinerFeature(feature_type=MinerFeatureType.EXTERNAL_FAN_CONTROL, controller_id=FAN_CONTROLLER)],
    )


def fan_step(command: FeatureCommand, **kwargs) -> HookStep:
    return HookStep(type=HookStepType.FEATURE_COMMAND, command=command, **kwargs)


def build(miner: Miner, ports, others=(), sleep=None, notifiers=None):
    repo = InMemoryMinerActionHookRepository()
    bus = FakeEventBus()
    adapter = FakeAdapterService({miner.id: ports, **{o.id: p for o, p in others}}, notifiers)
    miners = FakeMinerRepo(miner, *[o for o, _ in others])
    service = MinerActionHookService(
        adapter_service=adapter,  # type: ignore[arg-type]
        hook_repo=repo,
        miner_repo=miners,  # type: ignore[arg-type]
        event_bus=bus,  # type: ignore[arg-type]
        sleep=sleep or FakeSleep(),
    )
    return service, bus, adapter, miners


def add(
    service: MinerActionHookService, miner: Miner, phase: HookPhase, *steps: HookStep, **trigger
) -> MinerActionHook:
    actions = trigger.pop("actions", (MinerAction.START,))
    return service.add_hook(
        miner_id=miner.id,
        name="Fan",
        trigger=HookTrigger(actions=actions, phase=phase, **trigger),
        steps=list(steps),
    )


def completed(miner: Miner, action=MinerAction.STOP, success=True, skipped=None, origin=None):
    return MinerActionCompletedEvent(
        miner_id=miner.id,
        miner_name=miner.name,
        action=action,
        origin=origin or ActionOrigin.manual(),
        success=success,
        skipped_reason=skipped,
    )


# --- Management ---


class TestManagement:
    def test_invalid_hook_rejected(self):
        miner = make_miner()
        service, *_ = build(miner, {})
        with pytest.raises(InvalidMinerActionHookError):
            add(
                service,
                miner,
                HookPhase.AFTER,
                fan_step(FeatureCommand.EXTERNAL_FAN_OFF, on_failure=FailurePolicy.ABORT_ACTION),
            )

    @pytest.mark.asyncio
    async def test_removed_miner_takes_its_hooks(self):
        miner = make_miner()
        service, *_ = build(miner, {})
        add(service, miner, HookPhase.AFTER, fan_step(FeatureCommand.EXTERNAL_FAN_OFF))
        await service.on_configuration_updated(
            ConfigurationUpdatedEvent(
                entity_type=ConfigurationUpdatedEventType.MINER, entity_id=miner.id, action=ConfigurationAction.REMOVED
            )
        )
        assert service.list_hooks(miner.id) == []


# --- Before the action ---


class TestBefore:
    @pytest.mark.asyncio
    async def test_runs_steps_in_order(self):
        miner, fan = make_miner(), FakeFan()
        sleep = FakeSleep()
        service, bus, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan}, sleep=sleep)
        add(
            service,
            miner,
            HookPhase.BEFORE,
            fan_step(FeatureCommand.EXTERNAL_FAN_ON),
            HookStep(type=HookStepType.WAIT, wait_seconds=30),
            fan_step(FeatureCommand.EXTERNAL_FAN_SPEED, speed_percent=60),
        )
        assert await service.run_before(miner, MinerAction.START, ActionOrigin.manual()) is None
        assert fan.calls == ["on", "speed 60"]
        assert sleep.waits == [30]
        assert bus.reports()[0].success

    @pytest.mark.asyncio
    async def test_not_run_for_other_actions_or_origins(self):
        miner, fan = make_miner(), FakeFan()
        service, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan})
        add(
            service,
            miner,
            HookPhase.BEFORE,
            fan_step(FeatureCommand.EXTERNAL_FAN_ON),
            origin=HookOriginFilter.AUTOMATIC,
        )
        await service.run_before(miner, MinerAction.STOP, ActionOrigin.optimization(None, "Solar"))
        await service.run_before(miner, MinerAction.START, ActionOrigin.manual())
        assert fan.calls == []

    @pytest.mark.asyncio
    async def test_failing_step_with_abort_policy_aborts(self):
        miner, fan = make_miner(), FakeFan(works=False)
        service, bus, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan})
        add(
            service,
            miner,
            HookPhase.BEFORE,
            fan_step(FeatureCommand.EXTERNAL_FAN_ON, on_failure=FailurePolicy.ABORT_ACTION),
            fan_step(FeatureCommand.EXTERNAL_FAN_SPEED, speed_percent=80),
        )
        reason = await service.run_before(miner, MinerAction.START, ActionOrigin.manual())
        assert reason is not None and "aborted by hook 'Fan'" in reason
        assert fan.calls == ["on"]
        assert bus.reports()[0].aborted

    @pytest.mark.asyncio
    async def test_failing_step_with_continue_policy_goes_on(self):
        miner, fan = make_miner(), FakeFan(works=False)
        service, bus, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan})
        add(
            service,
            miner,
            HookPhase.BEFORE,
            fan_step(FeatureCommand.EXTERNAL_FAN_ON),
            fan_step(FeatureCommand.EXTERNAL_FAN_SPEED, speed_percent=80),
        )
        assert await service.run_before(miner, MinerAction.START, ActionOrigin.manual()) is None
        assert fan.calls == ["on", "speed 80"]
        report = bus.reports()[0]
        assert not report.success and not report.aborted
        assert [o.status for o in report.outcomes] == [StepOutcomeStatus.FAILED, StepOutcomeStatus.FAILED]

    @pytest.mark.asyncio
    async def test_missing_feature_fails_the_step(self):
        miner = make_miner()
        service, bus, *_ = build(miner, {})
        add(
            service,
            miner,
            HookPhase.BEFORE,
            fan_step(FeatureCommand.EXTERNAL_FAN_ON, on_failure=FailurePolicy.ABORT_ACTION),
        )
        reason = await service.run_before(miner, MinerAction.START, ActionOrigin.manual())
        assert reason is not None and "no external fan control" in reason


# --- Wait until ---


class TestWaitUntil:
    def step(self, timeout: float = 60, poll: float = 10) -> HookStep:
        return HookStep(
            type=HookStepType.WAIT_UNTIL,
            reading=HookReading.OUTLET_TEMPERATURE,
            operator=ComparisonOperator.LT,
            threshold=40,
            timeout_seconds=timeout,
            poll_interval_seconds=poll,
            on_failure=FailurePolicy.ABORT_ACTION,
        )

    @pytest.mark.asyncio
    async def test_waits_until_the_threshold_is_met(self):
        miner, sleep = make_miner(), FakeSleep()
        sensor = FakeOutletSensor([55, 48, 39])
        service, bus, *_ = build(miner, {MinerFeatureType.OUTLET_TEMPERATURE_MONITORING: sensor}, sleep=sleep)
        add(service, miner, HookPhase.BEFORE, self.step())
        assert await service.run_before(miner, MinerAction.START, ActionOrigin.manual()) is None
        assert sleep.waits == [10, 10]

    @pytest.mark.asyncio
    async def test_times_out(self):
        miner, sleep = make_miner(), FakeSleep()
        service, *_ = build(
            miner, {MinerFeatureType.OUTLET_TEMPERATURE_MONITORING: FakeOutletSensor([50])}, sleep=sleep
        )
        add(service, miner, HookPhase.BEFORE, self.step(timeout=25, poll=10))
        reason = await service.run_before(miner, MinerAction.START, ActionOrigin.manual())
        assert reason is not None and "not reached in 25 seconds" in reason
        assert sleep.waits == [10, 10, 5]


# --- After the action ---


class TestAfter:
    @pytest.mark.asyncio
    async def test_runs_after_a_successful_action(self):
        miner, fan = make_miner(), FakeFan()
        sleep = FakeSleep()
        service, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan}, sleep=sleep)
        add(
            service,
            miner,
            HookPhase.AFTER,
            fan_step(FeatureCommand.EXTERNAL_FAN_OFF, delay_seconds=300),
            actions=(MinerAction.STOP,),
        )
        await service.on_miner_action_completed(completed(miner))
        await service.pending_task(miner.id)
        assert fan.calls == ["off"]
        assert sleep.waits == [300]
        assert service.pending_task(miner.id) is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize("success,skipped", [(False, None), (True, "the miner is already off")])
    async def test_not_run_after_a_failed_or_skipped_action(self, success, skipped):
        miner, fan = make_miner(), FakeFan()
        service, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan})
        add(service, miner, HookPhase.AFTER, fan_step(FeatureCommand.EXTERNAL_FAN_OFF), actions=(MinerAction.STOP,))
        await service.on_miner_action_completed(completed(miner, success=success, skipped=skipped))
        assert service.pending_task(miner.id) is None
        assert fan.calls == []

    @pytest.mark.asyncio
    async def test_new_action_cancels_pending_steps(self):
        miner, fan = make_miner(), FakeFan()
        service, bus, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan}, sleep=FakeSleep(block=True))
        add(
            service,
            miner,
            HookPhase.AFTER,
            fan_step(FeatureCommand.EXTERNAL_FAN_OFF, delay_seconds=300),
            actions=(MinerAction.STOP,),
        )
        await service.on_miner_action_completed(completed(miner))
        task = service.pending_task(miner.id)
        await asyncio.sleep(0)

        service.cancel_pending(miner.id)
        with pytest.raises(asyncio.CancelledError):
            await task
        assert fan.calls == []
        assert bus.reports()[0].cancelled

    @pytest.mark.asyncio
    async def test_shared_fan_kept_on_while_another_miner_runs(self):
        miner, fan = make_miner(), FakeFan()
        other = make_miner("S21")
        running = ports_for(FakePlug(powered=True), FakeFirmware(MiningStatus.MINING))
        service, bus, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan}, others=[(other, running)])
        add(
            service,
            miner,
            HookPhase.AFTER,
            fan_step(FeatureCommand.EXTERNAL_FAN_OFF, skip_if_shared_in_use=True),
            actions=(MinerAction.STOP,),
        )
        await service.on_miner_action_completed(completed(miner))
        await service.pending_task(miner.id)
        assert fan.calls == []
        outcome = bus.reports()[0].outcomes[0]
        assert outcome.status == StepOutcomeStatus.SKIPPED and "S21" in outcome.message

    @pytest.mark.asyncio
    async def test_shared_fan_turned_off_when_the_others_are_off(self):
        miner, fan = make_miner(), FakeFan()
        other = make_miner("S21")
        service, *_ = build(
            miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan}, others=[(other, ports_for(FakePlug(powered=False)))]
        )
        add(
            service,
            miner,
            HookPhase.AFTER,
            fan_step(FeatureCommand.EXTERNAL_FAN_OFF, skip_if_shared_in_use=True),
            actions=(MinerAction.STOP,),
        )
        await service.on_miner_action_completed(completed(miner))
        await service.pending_task(miner.id)
        assert fan.calls == ["off"]

    @pytest.mark.asyncio
    async def test_notify_step(self):
        miner, notifier = make_miner(), FakeNotifier()
        notifier_id = uuid.uuid4()
        service, *_ = build(miner, {}, notifiers={notifier_id: notifier})
        add(
            service,
            miner,
            HookPhase.AFTER,
            HookStep(type=HookStepType.NOTIFY, notifier_id=notifier_id, message="{miner}: {action} done"),
            actions=(MinerAction.STOP,),
        )
        await service.on_miner_action_completed(completed(miner))
        await service.pending_task(miner.id)
        assert notifier.sent == [("Fan: S19", "S19: stop done")]


# --- Dry run ---


class TestDryRun:
    @pytest.mark.asyncio
    async def test_commands_nothing_and_does_not_wait(self):
        miner, fan, notifier = make_miner(), FakeFan(), FakeNotifier()
        notifier_id, sleep = uuid.uuid4(), FakeSleep()
        service, *_ = build(
            miner,
            {
                MinerFeatureType.EXTERNAL_FAN_CONTROL: fan,
                MinerFeatureType.OUTLET_TEMPERATURE_MONITORING: FakeOutletSensor([45]),
            },
            sleep=sleep,
            notifiers={notifier_id: notifier},
        )
        hook = add(
            service,
            miner,
            HookPhase.AFTER,
            fan_step(FeatureCommand.EXTERNAL_FAN_OFF, delay_seconds=60),
            HookStep(type=HookStepType.WAIT, wait_seconds=30),
            HookStep(
                type=HookStepType.WAIT_UNTIL,
                reading=HookReading.OUTLET_TEMPERATURE,
                operator=ComparisonOperator.LT,
                threshold=40,
                timeout_seconds=60,
            ),
            HookStep(type=HookStepType.NOTIFY, notifier_id=notifier_id, message="done"),
            actions=(MinerAction.STOP,),
        )
        report = await service.dry_run(hook.id)
        assert report.dry_run and report.success
        assert fan.calls == [] and notifier.sent == [] and sleep.waits == []
        assert all(o.message.startswith("would") for o in report.outcomes)
        assert "now 45, not met" in report.outcomes[2].message

    @pytest.mark.asyncio
    async def test_reports_missing_features(self):
        miner = make_miner()
        service, *_ = build(miner, {})
        hook = add(
            service, miner, HookPhase.AFTER, fan_step(FeatureCommand.EXTERNAL_FAN_OFF), actions=(MinerAction.STOP,)
        )
        report = await service.dry_run(hook.id)
        assert not report.success
        assert report.outcomes[0].status == StepOutcomeStatus.FAILED


# --- Through the miner action entry point ---


class TestEntryPoint:
    def make(self, fan: FakeFan, powered: bool = False):
        miner = make_miner()
        plug = FakePlug(powered=powered)
        ports = {**ports_for(plug), MinerFeatureType.EXTERNAL_FAN_CONTROL: fan}
        hooks, bus, adapter, miners = build(miner, ports)
        actions = MinerActionService(
            adapter_service=adapter,  # type: ignore[arg-type]
            miner_repo=miners,  # type: ignore[arg-type]
            event_bus=bus,  # type: ignore[arg-type]
            hook_service=hooks,
        )
        return miner, plug, hooks, actions

    @pytest.mark.asyncio
    async def test_before_hook_runs_before_the_commands(self):
        fan = FakeFan()
        miner, plug, hooks, actions = self.make(fan)
        add(hooks, miner, HookPhase.BEFORE, fan_step(FeatureCommand.EXTERNAL_FAN_ON))
        result = await actions.execute(
            MinerActionRequest(miner_id=miner.id, action=MinerAction.START, origin=ActionOrigin.manual())
        )
        assert result.success
        assert fan.calls == ["on"] and "power_on" in plug.calls

    @pytest.mark.asyncio
    async def test_aborting_hook_cancels_the_action(self):
        fan = FakeFan(works=False)
        miner, plug, hooks, actions = self.make(fan)
        add(
            hooks,
            miner,
            HookPhase.BEFORE,
            fan_step(FeatureCommand.EXTERNAL_FAN_ON, on_failure=FailurePolicy.ABORT_ACTION),
        )
        result = await actions.execute(
            MinerActionRequest(miner_id=miner.id, action=MinerAction.START, origin=ActionOrigin.manual())
        )
        assert not result.success
        assert result.error is not None and "aborted by hook 'Fan'" in result.error
        assert "power_on" not in plug.calls

    @pytest.mark.asyncio
    async def test_no_hooks_for_a_skipped_action(self):
        fan = FakeFan()
        miner, plug, hooks, actions = self.make(fan, powered=True)
        add(hooks, miner, HookPhase.BEFORE, fan_step(FeatureCommand.EXTERNAL_FAN_ON))
        result = await actions.execute(
            MinerActionRequest(miner_id=miner.id, action=MinerAction.START, origin=ActionOrigin.manual())
        )
        assert result.skipped
        assert fan.calls == []


# --- Last run ---


class TestLastRun:
    @pytest.mark.asyncio
    async def test_recorded_for_real_runs(self):
        miner, fan = make_miner(), FakeFan(works=False)
        service, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: fan})
        hook = add(service, miner, HookPhase.BEFORE, fan_step(FeatureCommand.EXTERNAL_FAN_ON))
        origin = ActionOrigin.optimization(None, "Solar")
        await service.run_before(miner, MinerAction.START, origin)

        run = service.get_hook(hook.id).last_run
        assert run is not None
        assert run.action == MinerAction.START
        assert run.origin_type == origin.type
        assert run.report.outcomes[0].status == StepOutcomeStatus.FAILED

    @pytest.mark.asyncio
    async def test_recorded_when_cancelled(self):
        miner = make_miner()
        service, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: FakeFan()}, sleep=FakeSleep(block=True))
        hook = add(
            service,
            miner,
            HookPhase.AFTER,
            fan_step(FeatureCommand.EXTERNAL_FAN_OFF, delay_seconds=300),
            actions=(MinerAction.STOP,),
        )
        await service.on_miner_action_completed(completed(miner))
        task = service.pending_task(miner.id)
        await asyncio.sleep(0)
        service.cancel_pending(miner.id)
        with pytest.raises(asyncio.CancelledError):
            await task
        run = service.get_hook(hook.id).last_run
        assert run is not None and run.report.cancelled

    @pytest.mark.asyncio
    async def test_dry_run_not_recorded_and_edit_keeps_it(self):
        miner = make_miner()
        service, *_ = build(miner, {MinerFeatureType.EXTERNAL_FAN_CONTROL: FakeFan()})
        hook = add(service, miner, HookPhase.BEFORE, fan_step(FeatureCommand.EXTERNAL_FAN_ON))
        await service.dry_run(hook.id)
        assert service.get_hook(hook.id).last_run is None

        await service.run_before(miner, MinerAction.START, ActionOrigin.manual())
        service.update_hook(hook.id, "Renamed", hook.trigger, hook.steps)
        assert service.get_hook(hook.id).last_run is not None
