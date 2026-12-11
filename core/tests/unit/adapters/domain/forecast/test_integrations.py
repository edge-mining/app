"""Unit tests for the forecast configurations built from Home Assistant integrations."""

from edge_mining.adapters.domain.forecast.integrations import (
    FORECAST_SOLAR,
    suggest_home_assistant_forecast_configs,
    unit_field_for,
)
from edge_mining.shared.external_services.value_objects import (
    ExternalServiceEntity,
    ExternalServiceIntegrationEntry,
)


def forecast_solar_entities(entry_id: str, prefix: str = "") -> list[ExternalServiceEntity]:
    """All the Forecast.Solar sensors of one plane, with the units the integration reports."""
    return [
        ExternalServiceEntity(
            entity_id=f"sensor.{prefix}{key}",
            name=key,
            unit="W" if key.startswith("power") else "kWh",
            integration="forecast_solar",
            key=key,
            config_entry_id=entry_id,
        )
        for key in FORECAST_SOLAR.entities.values()
    ]


ENTRIES = [
    ExternalServiceIntegrationEntry(entry_id="south", integration="forecast_solar", title="South roof"),
    ExternalServiceIntegrationEntry(entry_id="east", integration="forecast_solar", title="East roof"),
]


class TestSuggestHomeAssistantForecastConfigs:
    """Tests for suggest_home_assistant_forecast_configs."""

    def test_fills_every_field_of_a_plane(self):
        suggestions = suggest_home_assistant_forecast_configs(forecast_solar_entities("south"), ENTRIES)

        assert len(suggestions) == 1
        suggestion = suggestions[0]
        assert suggestion.integration == "forecast_solar"
        assert suggestion.integration_name == "Forecast.Solar"
        assert suggestion.entry_id == "south"
        assert suggestion.title == "South roof"
        assert suggestion.missing_fields == []
        assert suggestion.config["entity_forecast_power_actual_h"] == "sensor.power_production_now"
        assert suggestion.config["unit_forecast_power_actual_h"] == "W"
        assert suggestion.config["entity_forecast_energy_remaining_today"] == (
            "sensor.energy_production_today_remaining"
        )
        assert suggestion.config["unit_forecast_energy_remaining_today"] == "kWh"
        assert len(suggestion.config) == 2 * len(FORECAST_SOLAR.entities)

    def test_one_suggestion_per_plane_sorted_by_title(self):
        entities = forecast_solar_entities("south") + forecast_solar_entities("east", prefix="east_")

        suggestions = suggest_home_assistant_forecast_configs(entities, ENTRIES)

        assert [s.title for s in suggestions] == ["East roof", "South roof"]
        assert suggestions[0].config["entity_forecast_energy_today"] == "sensor.east_energy_production_today"

    def test_matches_by_key_not_by_entity_id(self):
        entities = [
            ExternalServiceEntity(
                entity_id="sensor.stima_produzione_oggi",
                name="Stima produzione oggi",
                unit="kWh",
                integration="forecast_solar",
                key="energy_production_today",
                config_entry_id="south",
            )
        ]

        suggestion = suggest_home_assistant_forecast_configs(entities, ENTRIES)[0]

        assert suggestion.config == {
            "entity_forecast_energy_today": "sensor.stima_produzione_oggi",
            "unit_forecast_energy_today": "kWh",
        }
        assert "entity_forecast_power_actual_h" in suggestion.missing_fields

    def test_keeps_supported_units_and_defaults_the_others(self):
        entities = [
            ExternalServiceEntity(
                entity_id="sensor.power_production_now",
                name="now",
                unit="kW",
                integration="forecast_solar",
                key="power_production_now",
                config_entry_id="south",
            ),
            ExternalServiceEntity(
                entity_id="sensor.energy_production_today",
                name="today",
                unit="J",
                integration="forecast_solar",
                key="energy_production_today",
                config_entry_id="south",
            ),
        ]

        config = suggest_home_assistant_forecast_configs(entities, ENTRIES)[0].config

        assert config["unit_forecast_power_actual_h"] == "kW"
        assert config["unit_forecast_energy_today"] == "kWh"

    def test_ignores_other_integrations_and_entities_without_registry_data(self):
        entities = [
            ExternalServiceEntity(entity_id="sensor.power_production_now", name="no registry data"),
            ExternalServiceEntity(
                entity_id="sensor.solcast_power_now",
                name="Solcast",
                integration="solcast_solar",
                key="power_now",
                config_entry_id="solcast",
            ),
        ]

        assert suggest_home_assistant_forecast_configs(entities, ENTRIES) == []

    def test_falls_back_to_the_integration_name_without_a_config_entry(self):
        suggestion = suggest_home_assistant_forecast_configs(forecast_solar_entities("unknown"), [])[0]

        assert suggestion.title == "Forecast.Solar"


def test_unit_field_for():
    assert unit_field_for("entity_forecast_power_next_1h") == "unit_forecast_power_next_1h"
