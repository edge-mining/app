"""Notifications sent when an action on a miner completes.

The miner action service publishes ``MinerActionCompletedEvent`` for every action,
whoever requested it. This handler turns it into a notification, with the same
messages for manual and automatic actions, sent to:

- the notifiers of the optimization unit that decided the action;
- for a manual action, the notifiers of every optimization unit the miner belongs to.

An action skipped because the miner was already in the requested state is not notified.
"""

from typing import List, Optional, Tuple

from edge_mining.application.interfaces import AdapterServiceInterface, EventBusInterface
from edge_mining.domain.common import EntityId
from edge_mining.domain.miner.common import ActionOriginType, MinerAction
from edge_mining.domain.miner.events import MinerActionCompletedEvent
from edge_mining.domain.optimization_unit.ports import EnergyOptimizationUnitRepository
from edge_mining.shared.logging.port import LoggerPort

ACTION_LABELS = {
    MinerAction.START: "start",
    MinerAction.STOP: "stop",
    MinerAction.PAUSE: "pause mining",
    MinerAction.RESUME: "resume mining",
    MinerAction.POWER_ON: "power on",
    MinerAction.POWER_OFF: "power off",
}


def format_action_notification(event: MinerActionCompletedEvent) -> Tuple[str, str]:
    """The title and message of the notification for a completed action."""
    label = ACTION_LABELS[event.action] if event.action else "action"
    miner = event.miner_name or str(event.miner_id)

    if event.origin.type == ActionOriginType.OPTIMIZATION:
        origin = f"Decided by optimization unit '{event.origin.optimization_unit_name}'"
        if event.origin.policy_name:
            origin += f" (policy '{event.origin.policy_name}')"
        origin += "."
    else:
        origin = "Requested manually."

    if event.success:
        title = f"Miner {label} done: {miner}"
        status = ""
        if event.old_status and event.new_status:
            status = f" Status: {event.old_status.value} -> {event.new_status.value}."
        message = f"Miner {miner} ({event.miner_id}): {label} done.{status} {origin}"
    else:
        title = f"Miner {label} failed: {miner}"
        reason = f" {event.error}." if event.error else ""
        message = f"Miner {miner} ({event.miner_id}): {label} failed.{reason} {origin}"

    return title, message


class MinerActionNotificationHandler:
    """Sends a notification for every completed action on a miner."""

    def __init__(
        self,
        adapter_service: AdapterServiceInterface,
        optimization_unit_repo: EnergyOptimizationUnitRepository,
        logger: Optional[LoggerPort] = None,
    ) -> None:
        self._adapter_service = adapter_service
        self._optimization_unit_repo = optimization_unit_repo
        self._logger = logger

    def subscribe(self, event_bus: EventBusInterface) -> None:
        """Register this handler on the event bus: notifications never delay the action."""
        event_bus.subscribe(MinerActionCompletedEvent, self.on_miner_action_completed, blocking=False)

    def _notifier_ids(self, event: MinerActionCompletedEvent) -> List[EntityId]:
        """The notifiers of the deciding unit, or of every unit of the miner for a manual action."""
        if event.origin.type == ActionOriginType.OPTIMIZATION:
            if event.origin.optimization_unit_id is None:
                return []
            unit = self._optimization_unit_repo.get_by_id(event.origin.optimization_unit_id)
            return list(unit.notifier_ids) if unit else []

        notifier_ids: List[EntityId] = []
        for unit in self._optimization_unit_repo.get_all():
            if event.miner_id in unit.target_miner_ids:
                notifier_ids.extend(nid for nid in unit.notifier_ids if nid not in notifier_ids)
        return notifier_ids

    async def on_miner_action_completed(self, event: MinerActionCompletedEvent) -> None:
        """Notify the outcome of the action, unless it was skipped."""
        if event.skipped_reason is not None:
            return

        notifier_ids = self._notifier_ids(event)
        if not notifier_ids:
            return

        notifiers = await self._adapter_service.get_notifiers(notifier_ids)
        title, message = format_action_notification(event)
        for notifier in notifiers:
            try:
                if not await notifier.send_notification(title, message) and self._logger:
                    self._logger.warning(f"Notifier {type(notifier).__name__} reported failure for: {title}")
            except Exception as e:  # pylint: disable=broad-exception-caught
                if self._logger:
                    self._logger.error(f"Failed to send notification via {type(notifier).__name__}: {e}")
