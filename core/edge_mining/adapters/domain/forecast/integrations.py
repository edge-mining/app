"""
Ready-made configurations for the Home Assistant forecast provider, built from
the forecast integrations installed in Home Assistant.

Each integration exposes its sensors under stable keys (the entity registry
translation key), independent of the language and of renamed entity ids. The
mappings below pair those keys with the configuration fields of the provider.
To support another integration, add a mapping to HOME_ASSISTANT_FORECAST_INTEGRATIONS.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Sequence

from edge_mining.shared.external_services.value_objects import (
    ExternalServiceEntity,
    ExternalServiceIntegrationEntry,
)

POWER_UNITS = ("W", "kW", "MW")
ENERGY_UNITS = ("Wh", "kWh", "MWh")


@dataclass(frozen=True)
class ForecastIntegrationMapping:
    """How the sensors of an integration fill the forecast provider configuration."""

    integration: str
    name: str
    # configuration entity field -> integration sensor key
    entities: Dict[str, str]


FORECAST_SOLAR = ForecastIntegrationMapping(
    integration="forecast_solar",
    name="Forecast.Solar",
    entities={
        "entity_forecast_power_actual_h": "power_production_now",
        "entity_forecast_power_next_1h": "power_production_next_hour",
        "entity_forecast_power_next_12h": "power_production_next_12hours",
        "entity_forecast_power_next_24h": "power_production_next_24hours",
        "entity_forecast_energy_actual_h": "energy_current_hour",
        "entity_forecast_energy_next_1h": "energy_next_hour",
        "entity_forecast_energy_today": "energy_production_today",
        "entity_forecast_energy_tomorrow": "energy_production_tomorrow",
        "entity_forecast_energy_remaining_today": "energy_production_today_remaining",
    },
)

HOME_ASSISTANT_FORECAST_INTEGRATIONS: Sequence[ForecastIntegrationMapping] = (FORECAST_SOLAR,)


@dataclass(frozen=True)
class ForecastConfigSuggestion:
    """A forecast provider configuration filled in from one integration instance."""

    integration: str
    integration_name: str
    entry_id: str
    title: str
    config: Dict[str, str]
    # Configuration entity fields the integration instance did not provide.
    missing_fields: List[str] = field(default_factory=list)


def unit_field_for(entity_field: str) -> str:
    """Name of the unit field paired with an entity field."""
    return "unit_" + entity_field.removeprefix("entity_")


def _unit_for(entity_field: str, unit: str | None) -> str:
    """The entity's unit when the provider supports it, otherwise the field default."""
    is_power = "_power_" in entity_field
    options = POWER_UNITS if is_power else ENERGY_UNITS
    if unit in options:
        return unit
    return "W" if is_power else "kWh"


def suggest_home_assistant_forecast_configs(
    entities: Sequence[ExternalServiceEntity],
    entries: Sequence[ExternalServiceIntegrationEntry],
    mappings: Sequence[ForecastIntegrationMapping] = HOME_ASSISTANT_FORECAST_INTEGRATIONS,
) -> List[ForecastConfigSuggestion]:
    """One suggestion per configured instance of a supported forecast integration."""
    titles = {entry.entry_id: entry.title for entry in entries}
    suggestions: List[ForecastConfigSuggestion] = []

    for mapping in mappings:
        by_entry: Dict[str, Dict[str, ExternalServiceEntity]] = {}
        for entity in entities:
            if entity.integration != mapping.integration or not entity.key or not entity.config_entry_id:
                continue
            by_entry.setdefault(entity.config_entry_id, {})[entity.key] = entity

        for entry_id, by_key in by_entry.items():
            config: Dict[str, str] = {}
            missing: List[str] = []
            for entity_field, key in mapping.entities.items():
                entity = by_key.get(key)
                if entity is None:
                    missing.append(entity_field)
                    continue
                config[entity_field] = entity.entity_id
                config[unit_field_for(entity_field)] = _unit_for(entity_field, entity.unit)

            if not config:
                continue
            suggestions.append(
                ForecastConfigSuggestion(
                    integration=mapping.integration,
                    integration_name=mapping.name,
                    entry_id=entry_id,
                    title=titles.get(entry_id, mapping.name),
                    config=config,
                    missing_fields=missing,
                )
            )

    return sorted(suggestions, key=lambda s: (s.integration_name, s.title))
