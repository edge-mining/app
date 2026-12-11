"""Collection of Value Objects for the External Service domain of the Edge Mining application."""

from dataclasses import dataclass
from typing import List, Optional

from edge_mining.domain.common import ValueObject
from edge_mining.domain.energy.entities import EnergyMonitor
from edge_mining.domain.forecast.entities import ForecastProvider
from edge_mining.domain.home_load.entities import EnergyLoadForecastProvider, EnergyLoadHistoryProvider
from edge_mining.domain.miner.entities import MinerController
from edge_mining.domain.notification.entities import Notifier


@dataclass(frozen=True)
class ExternalServiceEntity(ValueObject):
    """Value Object for an entity (e.g. a sensor or a switch) exposed by an External Service"""

    entity_id: str
    name: str
    unit: Optional[str] = None
    # Integration that provides the entity (e.g. "forecast_solar"), when known.
    integration: Optional[str] = None
    # Key of the entity within its integration (e.g. "power_production_now"),
    # stable across languages and renames.
    key: Optional[str] = None
    # Configured instance of the integration the entity belongs to.
    config_entry_id: Optional[str] = None


@dataclass(frozen=True)
class ExternalServiceIntegrationEntry(ValueObject):
    """Value Object for a configured instance of an integration in an External Service
    (e.g. one Forecast.Solar plane in Home Assistant)."""

    entry_id: str
    integration: str
    title: str


@dataclass(frozen=True)
class ExternalServiceLinkedEntities(ValueObject):
    """Value Object for entities linked to an External Service"""

    miner_controllers: List[MinerController]
    energy_monitors: List[EnergyMonitor]
    forecast_providers: List[ForecastProvider]
    energy_load_forecast_providers: List[EnergyLoadForecastProvider]
    energy_load_history_providers: List[EnergyLoadHistoryProvider]
    notifiers: List[Notifier]
