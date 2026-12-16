"""Automation domain events."""

from dataclasses import dataclass
from typing import Optional

from edge_mining.domain.common import DomainEvent, EntityId
from edge_mining.domain.miner.common import MinerAction
from edge_mining.domain.automation.value_objects import HookExecutionReport


@dataclass
class MinerActionHookExecutedEvent(DomainEvent):
    """Event emitted when a hook has run around an action on a miner, or as a dry run."""

    miner_id: Optional[EntityId] = None
    miner_name: str = ""
    action: Optional[MinerAction] = None
    report: Optional[HookExecutionReport] = None
