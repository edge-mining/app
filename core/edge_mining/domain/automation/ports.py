"""Collection of Ports for the Automation domain of the Edge Mining application."""

from abc import ABC, abstractmethod
from typing import List, Optional

from edge_mining.domain.automation.aggregate_roots import MinerActionHook
from edge_mining.domain.automation.value_objects import HookRun
from edge_mining.domain.common import EntityId


class MinerActionHookRepository(ABC):
    """Interface for accessing miner action hooks."""

    @abstractmethod
    def add(self, hook: MinerActionHook) -> None:
        """Adds a hook."""
        raise NotImplementedError

    @abstractmethod
    def get_by_id(self, hook_id: EntityId) -> Optional[MinerActionHook]:
        """Gets a hook by its ID."""
        raise NotImplementedError

    @abstractmethod
    def get_all(self) -> List[MinerActionHook]:
        """Gets all the hooks."""
        raise NotImplementedError

    @abstractmethod
    def get_by_miner_id(self, miner_id: EntityId) -> List[MinerActionHook]:
        """Gets the hooks of a miner, in creation order."""
        raise NotImplementedError

    @abstractmethod
    def update(self, hook: MinerActionHook) -> None:
        """Updates the definition of a hook, leaving its last run as it is."""
        raise NotImplementedError

    @abstractmethod
    def save_last_run(self, hook_id: EntityId, run: HookRun) -> None:
        """Records the last run of a hook, leaving its definition as it is."""
        raise NotImplementedError

    @abstractmethod
    def remove(self, hook_id: EntityId) -> None:
        """Removes a hook."""
        raise NotImplementedError

    @abstractmethod
    def remove_by_miner_id(self, miner_id: EntityId) -> None:
        """Removes every hook of a miner."""
        raise NotImplementedError
