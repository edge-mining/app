"""Miner domain events."""

from dataclasses import dataclass, field
from typing import Optional, Tuple

from edge_mining.domain.common import DomainEvent, EntityId
from edge_mining.domain.miner.common import MinerAction, MinerActionStep, MinerStatus
from edge_mining.domain.miner.value_objects import ActionOrigin


@dataclass
class MinerStateChangedEvent(DomainEvent):
    """Event emitted when a miner changes state (started/stopped)."""

    miner_id: Optional[EntityId] = None
    miner_name: str = ""
    old_status: Optional[MinerStatus] = None
    new_status: Optional[MinerStatus] = None


@dataclass
class MinerActionCompletedEvent(DomainEvent):
    """Event emitted when an action requested on a miner has been executed, skipped or has failed."""

    miner_id: Optional[EntityId] = None
    miner_name: str = ""
    action: Optional[MinerAction] = None
    origin: ActionOrigin = field(default_factory=ActionOrigin.manual)
    success: bool = False
    steps: Tuple[MinerActionStep, ...] = ()
    skipped_reason: Optional[str] = None
    error: Optional[str] = None
    old_status: Optional[MinerStatus] = None
    new_status: Optional[MinerStatus] = None
