"""Collection of Exceptions for the Automation domain of the Edge Mining application."""

from edge_mining.domain.exceptions import DomainError


class AutomationError(DomainError):
    """Errors related to automations."""


class MinerActionHookNotFoundError(AutomationError):
    """Miner action hook not found."""


class InvalidMinerActionHookError(AutomationError):
    """The miner action hook is not valid."""
