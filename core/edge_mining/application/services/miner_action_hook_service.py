"""Runs the hooks defined around the actions on miners.

- Hooks with the before phase run inside the action, through ``run_before``, after the
  action has been planned and before the commands to the miner, while the miner is
  reserved for the action. A failing step with the abort policy cancels the action.
- Hooks with the after phase run once ``MinerActionCompletedEvent`` reports a successful
  action that changed something. They run in the background, and a new action on the
  same miner cancels them through ``cancel_pending``.

Steps act on miner features, never on miners: a hook cannot request an action on a miner.
Steps waiting to run are kept in memory only: a restart drops them.
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Awaitable, Callable, Dict, List, Optional

from edge_mining.application.events.common import ConfigurationAction, ConfigurationUpdatedEventType
from edge_mining.application.events.configuration_events import ConfigurationUpdatedEvent
from edge_mining.application.interfaces import (
    AdapterServiceInterface,
    EventBusInterface,
    MinerActionHookServiceInterface,
)
from edge_mining.application.services.miner_status_reader import read_miner_status
from edge_mining.domain.automation.aggregate_roots import MinerActionHook
from edge_mining.domain.automation.common import (
    FailurePolicy,
    FeatureCommand,
    HookPhase,
    HookReading,
    HookStepType,
    StepOutcomeStatus,
)
from edge_mining.domain.automation.events import MinerActionHookExecutedEvent
from edge_mining.domain.automation.exceptions import InvalidMinerActionHookError, MinerActionHookNotFoundError
from edge_mining.domain.automation.ports import MinerActionHookRepository
from edge_mining.domain.automation.value_objects import (
    HookExecutionReport,
    HookRun,
    HookStep,
    HookStepOutcome,
    HookTrigger,
)
from edge_mining.domain.common import EntityId
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import MinerAction, MinerFeatureType, MinerStatus
from edge_mining.domain.miner.events import MinerActionCompletedEvent
from edge_mining.domain.miner.exceptions import MinerNotFoundError
from edge_mining.domain.miner.ports import (
    ExternalFanControlPort,
    ExternalFanSpeedMonitorPort,
    InletTemperatureMonitorPort,
    MinerRepository,
    OutletTemperatureMonitorPort,
    PowerMonitorPort,
)
from edge_mining.domain.miner.value_objects import ActionOrigin
from edge_mining.shared.logging.port import LoggerPort

Sleep = Callable[[float], Awaitable[None]]

ACTION_LABELS = {
    MinerAction.START: "start",
    MinerAction.STOP: "stop",
    MinerAction.PAUSE: "pause mining",
    MinerAction.RESUME: "resume mining",
    MinerAction.POWER_ON: "power on",
    MinerAction.POWER_OFF: "power off",
}

READING_FEATURES = {
    HookReading.INLET_TEMPERATURE: MinerFeatureType.INLET_TEMPERATURE_MONITORING,
    HookReading.OUTLET_TEMPERATURE: MinerFeatureType.OUTLET_TEMPERATURE_MONITORING,
    HookReading.EXTERNAL_FAN_SPEED: MinerFeatureType.FAN_SPEED_EXTERNAL_MONITORING,
    HookReading.POWER: MinerFeatureType.POWER_MONITORING,
}

COMMAND_LABELS = {
    FeatureCommand.EXTERNAL_FAN_ON: "turn the external fan on",
    FeatureCommand.EXTERNAL_FAN_OFF: "turn the external fan off",
    FeatureCommand.EXTERNAL_FAN_SPEED: "set the external fan speed",
}

# Statuses in which a miner needs the fan it shares with others
RUNNING_STATUSES = (MinerStatus.ON, MinerStatus.STARTING)


class StepFailure(Exception):
    """A step could not be done."""


class StepSkipped(Exception):
    """A step was not needed."""


class MinerActionHookService(MinerActionHookServiceInterface):
    """Manages the hooks of the miners and runs them around their actions."""

    def __init__(
        self,
        adapter_service: AdapterServiceInterface,
        hook_repo: MinerActionHookRepository,
        miner_repo: MinerRepository,
        event_bus: Optional[EventBusInterface] = None,
        logger: Optional[LoggerPort] = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._adapter_service = adapter_service
        self._hook_repo = hook_repo
        self._miner_repo = miner_repo
        self._event_bus = event_bus
        self._logger = logger
        self._sleep = sleep

        # After steps waiting to run, per miner
        self._pending: Dict[EntityId, asyncio.Task] = {}

    def subscribe(self, event_bus: EventBusInterface) -> None:
        """Register the handlers: after hooks are scheduled, never awaited, by the action."""
        event_bus.subscribe(MinerActionCompletedEvent, self.on_miner_action_completed, blocking=True)
        event_bus.subscribe(ConfigurationUpdatedEvent, self.on_configuration_updated, blocking=True)

    # --- Management ---

    def list_hooks(self, miner_id: Optional[EntityId] = None) -> List[MinerActionHook]:
        """The hooks of a miner, or every hook."""
        if miner_id is None:
            return self._hook_repo.get_all()
        return self._hook_repo.get_by_miner_id(miner_id)

    def get_hook(self, hook_id: EntityId) -> MinerActionHook:
        """A hook by its id."""
        hook = self._hook_repo.get_by_id(hook_id)
        if not hook:
            raise MinerActionHookNotFoundError(f"Hook with ID {hook_id} not found.")
        return hook

    def add_hook(
        self,
        miner_id: EntityId,
        name: str,
        trigger: HookTrigger,
        steps: List[HookStep],
        enabled: bool = True,
    ) -> MinerActionHook:
        """Create a hook on a miner."""
        self._get_miner(miner_id)
        hook = MinerActionHook(miner_id=miner_id, name=name, enabled=enabled, trigger=trigger, steps=list(steps))
        self._check(hook)
        self._hook_repo.add(hook)
        return hook

    def update_hook(
        self,
        hook_id: EntityId,
        name: str,
        trigger: HookTrigger,
        steps: List[HookStep],
        enabled: bool = True,
    ) -> MinerActionHook:
        """Replace the definition of a hook."""
        hook = self.get_hook(hook_id)
        hook.name = name
        hook.trigger = trigger
        hook.steps = list(steps)
        hook.enabled = enabled
        self._check(hook)
        self._hook_repo.update(hook)
        return hook

    def remove_hook(self, hook_id: EntityId) -> MinerActionHook:
        """Delete a hook."""
        hook = self.get_hook(hook_id)
        self._hook_repo.remove(hook_id)
        return hook

    def _check(self, hook: MinerActionHook) -> None:
        errors = hook.validate()
        if errors:
            raise InvalidMinerActionHookError(" ".join(errors))

    def _get_miner(self, miner_id: EntityId) -> Miner:
        miner = self._miner_repo.get_by_id(miner_id)
        if not miner:
            raise MinerNotFoundError(f"Miner with ID {miner_id} not found.")
        return miner

    async def on_configuration_updated(self, event: ConfigurationUpdatedEvent) -> None:
        """A removed miner takes its hooks with it."""
        if (
            event.entity_type == ConfigurationUpdatedEventType.MINER
            and event.action == ConfigurationAction.REMOVED
            and event.entity_id is not None
        ):
            miner_id = EntityId(uuid.UUID(str(event.entity_id)))
            self.cancel_pending(miner_id)
            self._hook_repo.remove_by_miner_id(miner_id)

    # --- Execution ---

    async def run_before(self, miner: Miner, action: MinerAction, origin: ActionOrigin) -> Optional[str]:
        """Run the before hooks of an action. Returns the reason when a step aborts the action."""
        for hook in self._matching(miner, action, HookPhase.BEFORE, origin):
            report = await self._run_hook(hook, miner, action, HookPhase.BEFORE, origin)
            if report.aborted:
                return f"aborted by hook '{hook.name}': {report.abort_reason}"
        return None

    def cancel_pending(self, miner_id: EntityId) -> None:
        """Cancel the after steps still waiting to run on a miner."""
        task = self._pending.pop(miner_id, None)
        if task and not task.done():
            if self._logger:
                self._logger.info(f"Miner {miner_id}: pending hook steps cancelled by a new action.")
            task.cancel()

    async def on_miner_action_completed(self, event: MinerActionCompletedEvent) -> None:
        """Schedule the after hooks of a successful action that changed something."""
        if not event.success or event.skipped_reason or event.miner_id is None or event.action is None:
            return
        miner = self._miner_repo.get_by_id(event.miner_id)
        if not miner:
            return
        hooks = self._matching(miner, event.action, HookPhase.AFTER, event.origin)
        if not hooks:
            return

        self.cancel_pending(miner.id)
        self._pending[miner.id] = asyncio.create_task(self._run_after(miner, event.action, event.origin, hooks))

    def pending_task(self, miner_id: EntityId) -> Optional[asyncio.Task]:
        """The after steps waiting to run on a miner, if any."""
        return self._pending.get(miner_id)

    async def _run_after(
        self, miner: Miner, action: MinerAction, origin: ActionOrigin, hooks: List[MinerActionHook]
    ) -> None:
        try:
            for hook in hooks:
                await self._run_hook(hook, miner, action, HookPhase.AFTER, origin)
        finally:
            if self._pending.get(miner.id) is asyncio.current_task():
                del self._pending[miner.id]

    async def dry_run(self, hook_id: EntityId, action: Optional[MinerAction] = None) -> HookExecutionReport:
        """Check a hook without commanding the devices, sending messages or waiting."""
        hook = self.get_hook(hook_id)
        miner = self._get_miner(hook.miner_id)
        action = action or hook.trigger.actions[0]
        return await self._run_hook(hook, miner, action, hook.trigger.phase, ActionOrigin.manual(), dry_run=True)

    def _matching(
        self, miner: Miner, action: MinerAction, phase: HookPhase, origin: ActionOrigin
    ) -> List[MinerActionHook]:
        return [h for h in self._hook_repo.get_by_miner_id(miner.id) if h.applies_to(action, phase, origin)]

    async def _run_hook(
        self,
        hook: MinerActionHook,
        miner: Miner,
        action: MinerAction,
        phase: HookPhase,
        origin: ActionOrigin,
        dry_run: bool = False,
    ) -> HookExecutionReport:
        outcomes: List[HookStepOutcome] = []
        aborted = False
        abort_reason: Optional[str] = None
        cancelled = False
        try:
            for index, step in enumerate(hook.steps, start=1):
                outcome = await self._run_step(index, step, miner, action, hook, dry_run)
                outcomes.append(outcome)
                if self._logger:
                    self._logger.info(
                        f"Miner {miner.name}, hook '{hook.name}', step {index} ({step.type.value}): "
                        f"{outcome.status.value}. {outcome.message}"
                    )
                if (
                    outcome.status == StepOutcomeStatus.FAILED
                    and step.on_failure == FailurePolicy.ABORT_ACTION
                    and phase == HookPhase.BEFORE
                ):
                    aborted = True
                    abort_reason = f"step {index} failed, {outcome.message}"
                    break
        except asyncio.CancelledError:
            cancelled = True
            raise
        finally:
            report = HookExecutionReport(
                hook_id=hook.id,
                hook_name=hook.name,
                phase=phase,
                outcomes=tuple(outcomes),
                aborted=aborted,
                abort_reason=abort_reason,
                cancelled=cancelled,
                dry_run=dry_run,
            )
            if not dry_run:
                self._save_last_run(hook, action, origin, report)
            await self._publish(miner, action, report)
        return report

    def _save_last_run(
        self, hook: MinerActionHook, action: MinerAction, origin: ActionOrigin, report: HookExecutionReport
    ) -> None:
        run = HookRun(ran_at=datetime.now(timezone.utc), action=action, origin_type=origin.type, report=report)
        try:
            self._hook_repo.save_last_run(hook.id, run)
        except Exception as e:  # pylint: disable=broad-exception-caught
            if self._logger:
                self._logger.error(f"Failed to record the run of hook '{hook.name}': {e}")

    async def _publish(self, miner: Miner, action: MinerAction, report: HookExecutionReport) -> None:
        if not self._event_bus:
            return
        try:
            await self._event_bus.publish(
                MinerActionHookExecutedEvent(miner_id=miner.id, miner_name=miner.name, action=action, report=report)
            )
        except Exception as e:  # pylint: disable=broad-exception-caught
            if self._logger:
                self._logger.error(f"Failed to publish the execution of hook '{report.hook_name}': {e}")

    async def _run_step(
        self,
        index: int,
        step: HookStep,
        miner: Miner,
        action: MinerAction,
        hook: MinerActionHook,
        dry_run: bool,
    ) -> HookStepOutcome:
        try:
            if step.delay_seconds and not dry_run:
                await self._sleep(step.delay_seconds)
            if step.type == HookStepType.FEATURE_COMMAND:
                message = await self._feature_command(step, miner, dry_run)
            elif step.type == HookStepType.NOTIFY:
                message = await self._notify(step, miner, action, hook, dry_run)
            elif step.type == HookStepType.WAIT:
                if dry_run:
                    message = f"would wait {step.wait_seconds:g} seconds"
                else:
                    await self._sleep(step.wait_seconds or 0.0)
                    message = f"waited {step.wait_seconds:g} seconds"
            else:
                message = await self._wait_until(step, miner, dry_run)
            status = StepOutcomeStatus.DONE
        except StepSkipped as e:
            status, message = StepOutcomeStatus.SKIPPED, str(e)
        except StepFailure as e:
            status, message = StepOutcomeStatus.FAILED, str(e)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # pylint: disable=broad-exception-caught
            status, message = StepOutcomeStatus.FAILED, f"unexpected error: {e}"
        return HookStepOutcome(index=index, type=step.type, status=status, message=message)

    async def _feature_command(self, step: HookStep, miner: Miner, dry_run: bool) -> str:
        port = await self._adapter_service.get_miner_feature_port(miner, MinerFeatureType.EXTERNAL_FAN_CONTROL)
        if not isinstance(port, ExternalFanControlPort):
            raise StepFailure("the miner has no external fan control")

        if step.command == FeatureCommand.EXTERNAL_FAN_OFF and step.skip_if_shared_in_use:
            user = await self._running_miner_sharing_fan(miner)
            if user:
                raise StepSkipped(f"the external fan is shared with miner {user.name}, which is running")

        label = COMMAND_LABELS[step.command] if step.command else "run the command"
        if step.command == FeatureCommand.EXTERNAL_FAN_SPEED:
            label = f"set the external fan speed to {step.speed_percent:g}%"
        if dry_run:
            return f"would {label}"

        if step.command == FeatureCommand.EXTERNAL_FAN_ON:
            done = await port.turn_on_external_fan()
        elif step.command == FeatureCommand.EXTERNAL_FAN_OFF:
            done = await port.turn_off_external_fan()
        else:
            done = await port.set_external_fan_speed(float(step.speed_percent or 0.0))
        if not done:
            raise StepFailure(f"the controller could not {label}")
        return f"done: {label}"

    async def _running_miner_sharing_fan(self, miner: Miner) -> Optional[Miner]:
        """Another active miner using the same external fan controller and running, if any."""
        feature = miner.get_active_feature(MinerFeatureType.EXTERNAL_FAN_CONTROL)
        if not feature:
            return None
        for other in self._miner_repo.get_all():
            if other.id == miner.id or not other.active:
                continue
            other_feature = other.get_active_feature(MinerFeatureType.EXTERNAL_FAN_CONTROL)
            if not other_feature or other_feature.controller_id != feature.controller_id:
                continue
            reading = await read_miner_status(self._adapter_service, other, self._logger)
            if reading.status in RUNNING_STATUSES:
                return other
        return None

    async def _notify(
        self,
        step: HookStep,
        miner: Miner,
        action: MinerAction,
        hook: MinerActionHook,
        dry_run: bool,
    ) -> str:
        if step.notifier_id is None:
            raise StepFailure("no notifier set")
        notifier = await self._adapter_service.get_notifier(step.notifier_id)
        if not notifier:
            raise StepFailure("the notifier is not available")
        if dry_run:
            return "would send the message"
        message = (step.message or "").replace("{miner}", miner.name).replace("{action}", ACTION_LABELS[action])
        if not await notifier.send_notification(f"{hook.name}: {miner.name}", message):
            raise StepFailure("the notifier could not send the message")
        return "message sent"

    async def _read(self, reading: HookReading, miner: Miner) -> Optional[float]:
        port = await self._adapter_service.get_miner_feature_port(miner, READING_FEATURES[reading])
        if isinstance(port, InletTemperatureMonitorPort) and reading == HookReading.INLET_TEMPERATURE:
            inlet = await port.get_inlet_temperature()
            return inlet.value if inlet else None
        if isinstance(port, OutletTemperatureMonitorPort) and reading == HookReading.OUTLET_TEMPERATURE:
            outlet = await port.get_outlet_temperature()
            return outlet.value if outlet else None
        if isinstance(port, ExternalFanSpeedMonitorPort) and reading == HookReading.EXTERNAL_FAN_SPEED:
            speed = await port.get_external_fan_speed()
            return speed.value if speed else None
        if isinstance(port, PowerMonitorPort) and reading == HookReading.POWER:
            power = await port.get_power()
            return float(power) if power is not None else None
        raise StepFailure(f"the miner has no {reading.value.replace('_', ' ')} reading")

    async def _wait_until(self, step: HookStep, miner: Miner, dry_run: bool) -> str:
        assert step.reading and step.operator and step.threshold is not None
        name = step.reading.value.replace("_", " ")
        condition = f"{name} {step.operator.value} {step.threshold:g}"

        value = await self._read(step.reading, miner)
        if dry_run:
            current = f"{value:g}" if value is not None else "unknown"
            met = value is not None and step.operator.compare(value, step.threshold)
            return f"would wait until {condition} (now {current}, {'met' if met else 'not met'})"

        waited = 0.0
        timeout = step.timeout_seconds or 0.0
        while value is None or not step.operator.compare(value, step.threshold):
            if waited >= timeout:
                current = f"{value:g}" if value is not None else "unknown"
                raise StepFailure(f"{condition} not reached in {timeout:g} seconds (last reading {current})")
            interval = min(step.poll_interval_seconds, timeout - waited)
            await self._sleep(interval)
            waited += interval
            value = await self._read(step.reading, miner)
        return f"{condition} reached"
