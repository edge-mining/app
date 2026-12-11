"""Validation schemas for forecast domain."""

import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Union, cast

from pydantic import BaseModel, Field, computed_field, field_serializer, field_validator

from edge_mining.adapters.domain.forecast.integrations import ForecastConfigSuggestion
from edge_mining.domain.common import EntityId, Timestamp, WattHours, Watts
from edge_mining.domain.forecast.aggregate_root import Forecast
from edge_mining.domain.forecast.common import ForecastProviderAdapter
from edge_mining.domain.forecast.entities import ForecastProvider
from edge_mining.domain.forecast.value_objects import ForecastInterval, ForecastPowerPoint, Sun
from edge_mining.shared.adapter_configs.forecast import (
    ForecastProviderDummySolarConfig,
    ForecastProviderHomeAssistantConfig,
)
from edge_mining.shared.adapter_maps.forecast import FORECAST_PROVIDER_CONFIG_TYPE_MAP
from edge_mining.shared.interfaces.config import ForecastProviderConfig
from edge_mining.shared.timezone import get_timezone
from edge_mining.shared.timezone import now as timezone_now


class ForecastPowerPointSchema(BaseModel):
    """Schema for ForecastPowerPoint value object."""

    timestamp: datetime = Field(..., description="Timestamp for the power prediction")
    power: float = Field(..., ge=0, description="Predicted power output in Watts")

    @field_validator("timestamp")
    @classmethod
    def ensure_aware_timestamp(cls, v: datetime) -> datetime:
        """Ensure timestamp is timezone-aware."""
        if v.tzinfo is None:
            return v.replace(tzinfo=get_timezone())
        return v

    @field_validator("power")
    @classmethod
    def validate_power(cls, v: float) -> float:
        """Validate power is non-negative."""
        if v < 0:
            raise ValueError("power must be non-negative")
        return v

    @classmethod
    def from_model(cls, power_point: ForecastPowerPoint) -> "ForecastPowerPointSchema":
        """Create ForecastPowerPointSchema from ForecastPowerPoint value object."""
        return cls(
            timestamp=power_point.timestamp,
            power=float(power_point.power),
        )

    def to_model(self) -> ForecastPowerPoint:
        """Convert ForecastPowerPointSchema to ForecastPowerPoint value object."""
        return ForecastPowerPoint(
            timestamp=Timestamp(self.timestamp),
            power=Watts(self.power),
        )


class ForecastIntervalSchema(BaseModel):
    """Schema for ForecastInterval value object."""

    start: datetime = Field(..., description="Start timestamp of the forecast interval")
    end: datetime = Field(..., description="End timestamp of the forecast interval")
    energy: Optional[float] = Field(default=None, ge=0, description="Total energy expected in WattHours")
    energy_remaining: Optional[float] = Field(default=None, ge=0, description="Remaining energy in WattHours")
    power_points: List[ForecastPowerPointSchema] = Field(
        default_factory=list, description="Power predictions within interval"
    )

    @field_validator("start", "end")
    @classmethod
    def ensure_aware_timestamps(cls, v: datetime) -> datetime:
        """Ensure timestamps are timezone-aware."""
        if v.tzinfo is None:
            return v.replace(tzinfo=get_timezone())
        return v

    @computed_field  # type: ignore[prop-decorator]
    @property
    def duration(self) -> float:
        """Calculate the duration of the interval in seconds."""
        return (self.end - self.start).total_seconds()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def avg_power(self) -> float:
        """Calculate the average power over the interval in Watts."""
        if not self.power_points:
            return 0.0

        total_power = sum(point.power for point in self.power_points)
        return total_power / len(self.power_points) if total_power else 0.0

    @field_validator("energy", "energy_remaining")
    @classmethod
    def validate_energy(cls, v: Optional[float]) -> Optional[float]:
        """Validate energy values are non-negative if provided."""
        if v is not None and v < 0:
            raise ValueError("energy values must be non-negative")
        return v

    @classmethod
    def from_model(cls, interval: ForecastInterval) -> "ForecastIntervalSchema":
        """Create ForecastIntervalSchema from ForecastInterval value object."""
        return cls(
            start=interval.start,
            end=interval.end,
            energy=float(interval.energy) if interval.energy is not None else None,
            energy_remaining=float(interval.energy_remaining) if interval.energy_remaining is not None else None,
            power_points=[ForecastPowerPointSchema.from_model(pp) for pp in interval.power_points],
        )

    def to_model(self) -> ForecastInterval:
        """Convert ForecastIntervalSchema to ForecastInterval value object."""
        return ForecastInterval(
            start=Timestamp(self.start),
            end=Timestamp(self.end),
            energy=WattHours(self.energy) if self.energy is not None else None,
            energy_remaining=WattHours(self.energy_remaining) if self.energy_remaining is not None else None,
            power_points=[pp.to_model() for pp in self.power_points],
        )


class SunSchema(BaseModel):
    """Schema for Sun value object."""

    dawn: datetime = Field(..., description="Dawn time")
    sunrise: datetime = Field(..., description="Sunrise time")
    noon: datetime = Field(..., description="Solar noon time")
    midnight: datetime = Field(..., description="Solar midnight time")
    sunset: datetime = Field(..., description="Sunset time")
    dusk: datetime = Field(..., description="Dusk time")
    daylight: float = Field(..., description="Daylight duration in seconds")
    night: float = Field(..., description="Night duration in seconds")
    twilight: float = Field(..., description="Twilight duration in seconds")
    azimuth: Optional[float] = Field(None, description="Sun azimuth in degrees")
    zenith: Optional[float] = Field(None, description="Sun zenith in degrees")
    elevation: Optional[float] = Field(None, description="Sun elevation in degrees")

    @field_validator("dawn", "sunrise", "noon", "midnight", "sunset", "dusk")
    @classmethod
    def ensure_aware_timestamps(cls, v: datetime) -> datetime:
        """Ensure timestamps are timezone-aware."""
        if v.tzinfo is None:
            return v.replace(tzinfo=get_timezone())
        return v

    @computed_field  # type: ignore[prop-decorator]
    @property
    def time_before_sunrise(self) -> Optional[float]:
        """Returns the time remaining until sunrise in seconds."""
        now = timezone_now()
        if self.sunrise < now:
            return None
        return (self.sunrise - now).total_seconds()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def time_after_sunrise(self) -> float:
        """Returns the time elapsed since sunrise in seconds."""
        return (timezone_now() - self.sunrise).total_seconds()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def time_before_sunset(self) -> Optional[float]:
        """Returns the time remaining until sunset in seconds."""
        now = timezone_now()
        if self.sunset < now:
            return None
        return (self.sunset - now).total_seconds()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def time_after_sunset(self) -> float:
        """Returns the time elapsed since sunset in seconds."""
        return (timezone_now() - self.sunset).total_seconds()

    @classmethod
    def from_model(cls, sun: Sun) -> "SunSchema":
        """Create schema from Sun value object."""
        return cls(
            dawn=sun.dawn,
            sunrise=sun.sunrise,
            noon=sun.noon,
            midnight=sun.midnight,
            sunset=sun.sunset,
            dusk=sun.dusk,
            daylight=sun.daylight.total_seconds(),
            night=sun.night.total_seconds(),
            twilight=sun.twilight.total_seconds(),
            azimuth=sun.azimuth,
            zenith=sun.zenith,
            elevation=sun.elevation,
        )

    def to_model(self) -> Sun:
        """Convert schema to Sun value object."""
        return Sun(
            dawn=self.dawn,
            sunrise=self.sunrise,
            noon=self.noon,
            midnight=self.midnight,
            sunset=self.sunset,
            dusk=self.dusk,
            daylight=timedelta(seconds=self.daylight),
            night=timedelta(seconds=self.night),
            twilight=timedelta(seconds=self.twilight),
            azimuth=self.azimuth,
            zenith=self.zenith,
            elevation=self.elevation,
        )


class ForecastSchema(BaseModel):
    """Schema for Forecast aggregate root."""

    id: str = Field(..., description="Unique identifier for the forecast")
    timestamp: datetime = Field(..., description="When this forecast was generated or last updated")
    intervals: List[ForecastIntervalSchema] = Field(default_factory=list, description="Forecast intervals")

    @field_validator("timestamp")
    @classmethod
    def ensure_aware_timestamp(cls, v: datetime) -> datetime:
        """Ensure timestamp is timezone-aware."""
        if v.tzinfo is None:
            return v.replace(tzinfo=get_timezone())
        return v

    @computed_field  # type: ignore[prop-decorator]
    @property
    def next_hour_power(self) -> Optional[float]:
        """Get the forecasted power for the next hour in Watts."""
        if not self.intervals:
            return None

        # Sort intervals by start time
        sorted_intervals = sorted(self.intervals, key=lambda i: i.start)

        # Find the first interval that starts in the next hour
        next_hour_start = timezone_now() + timedelta(hours=1)

        for interval in sorted_intervals:
            if interval.start <= next_hour_start < interval.end:
                # Get the average power in this interval
                return interval.avg_power

        return None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def avg_next_4_hours_power(self) -> float:
        """Get the average predicted power for the next 4 hours in Watts."""
        if not self.intervals:
            return 0.0

        # Sort intervals by start time
        sorted_intervals = sorted(self.intervals, key=lambda i: i.start)

        total_power = 0.0
        count = 0

        # Calculate average power over the next 4 hours
        now = timezone_now()
        four_hours_later = now + timedelta(hours=4)

        for interval in sorted_intervals:
            if interval.start < four_hours_later and interval.end > now:
                total_power += interval.avg_power
                count += 1

        if count == 0:
            return 0.0

        avg_power = total_power / count
        return round(avg_power, 3)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def next_hour_energy(self) -> float:
        """Get the predicted energy for the next hour in WattHours."""
        if not self.intervals:
            return 0.0

        now = timezone_now()
        one_hour_later = now + timedelta(hours=1)

        total_energy = 0.0

        for interval in self.intervals:
            # Calculate overlap window
            overlap_start = max(interval.start, now)
            overlap_end = min(interval.end, one_hour_later)

            if overlap_start < overlap_end and interval.energy is not None:
                # Calculate energy for the overlapping interval
                overlap_duration_sec = (overlap_end - overlap_start).total_seconds()
                interval_duration_sec = interval.duration

                if interval_duration_sec > 0:
                    # Compute the energy ratio for the overlapping interval
                    ratio = overlap_duration_sec / interval_duration_sec
                    total_energy += interval.energy * ratio

        return round(total_energy, 3)

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        """Validate that id is a valid UUID string."""
        try:
            uuid.UUID(v)
        except ValueError as exc:
            raise ValueError("id must be a valid UUID string") from exc
        return v

    @classmethod
    def from_model(cls, forecast: Forecast) -> "ForecastSchema":
        """Create ForecastSchema from Forecast aggregate root."""
        return cls(
            id=str(forecast.id),
            timestamp=forecast.timestamp,
            intervals=[ForecastIntervalSchema.from_model(interval) for interval in forecast.intervals],
        )

    def to_model(self) -> Forecast:
        """Convert ForecastSchema to Forecast aggregate root."""
        return Forecast(
            id=EntityId(uuid.UUID(self.id)),
            timestamp=Timestamp(self.timestamp),
            intervals=[interval.to_model() for interval in self.intervals],
        )

    @field_serializer("id")
    def serialize_id(self, value: str) -> str:
        """Serialize id field."""
        return str(value)

    class Config:
        """Pydantic configuration."""

        use_enum_values = True
        validate_assignment = True
        arbitrary_types_allowed = True
        json_encoders = {
            uuid.UUID: str,
            datetime: lambda v: v.isoformat(),
            timedelta: lambda v: v.total_seconds(),
        }


class ForecastProviderSchema(BaseModel):
    """Schema for ForecastProvider entity with complete validation."""

    id: str = Field(..., description="Unique identifier for the forecast provider")
    name: str = Field(default="", description="Forecast provider name")
    adapter_type: ForecastProviderAdapter = Field(
        default=ForecastProviderAdapter.DUMMY_SOLAR, description="Type of forecast provider adapter"
    )
    config: dict = Field(default={}, description="Forecast provider configuration")
    external_service_id: Optional[str] = Field(default=None, description="ID of external service")

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        """Validate that id is a valid UUID string."""
        try:
            uuid.UUID(v)
        except ValueError as exc:
            raise ValueError("id must be a valid UUID string") from exc
        return v

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate forecast provider name."""
        v = v.strip()
        if not v:
            v = ""
        return v

    @field_validator("adapter_type")
    @classmethod
    def validate_adapter_type(cls, v: str) -> ForecastProviderAdapter:
        """Validate that adapter_type is a recognized ForecastProviderAdapter."""
        adapter_values = [adapter.value for adapter in ForecastProviderAdapter]
        if v not in adapter_values:
            raise ValueError(f"adapter_type must be one of {adapter_values}")
        return ForecastProviderAdapter(v)

    @field_validator("external_service_id")
    @classmethod
    def validate_external_service_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate that external_service_id is a valid UUID string if provided."""
        if v is not None:
            try:
                uuid.UUID(v)
            except ValueError as exc:
                raise ValueError("external_service_id must be a valid UUID string") from exc
        return v

    @classmethod
    def from_model(cls, forecast_provider: ForecastProvider) -> "ForecastProviderSchema":
        """Create ForecastProviderSchema from a ForecastProvider domain model instance."""
        return cls(
            id=str(forecast_provider.id),
            name=forecast_provider.name,
            adapter_type=forecast_provider.adapter_type,
            config=forecast_provider.config.to_dict() if forecast_provider.config else {},
            external_service_id=(
                str(forecast_provider.external_service_id) if forecast_provider.external_service_id else None
            ),
        )

    @field_serializer("id")
    def serialize_id(self, value: str) -> str:
        """Serialize id field."""
        return str(value)

    @field_serializer("external_service_id")
    def serialize_external_service_id(self, value: Optional[str]) -> Optional[str]:
        """Serialize external_service_id field."""
        return str(value) if value is not None else None

    def to_model(self) -> ForecastProvider:
        """Convert ForecastProviderSchema to ForecastProvider domain model instance."""
        configuration: Optional[ForecastProviderConfig] = None
        if self.config:
            config_class = FORECAST_PROVIDER_CONFIG_TYPE_MAP.get(self.adapter_type, None)
            if config_class:
                configuration = cast(ForecastProviderConfig, config_class.from_dict(self.config))

        return ForecastProvider(
            id=EntityId(uuid.UUID(self.id)),
            name=self.name,
            adapter_type=self.adapter_type,
            config=configuration,
            external_service_id=EntityId(uuid.UUID(self.external_service_id)) if self.external_service_id else None,
        )

    class Config:
        """Pydantic configuration."""

        use_enum_values = True
        validate_assignment = True
        arbitrary_types_allowed = True
        json_encoders = {
            uuid.UUID: str,
            ForecastProviderAdapter: lambda v: v.value,
        }


class ForecastProviderCreateSchema(BaseModel):
    """Schema for creating a new forecast provider."""

    name: str = Field(default="", description="Forecast provider name")
    adapter_type: ForecastProviderAdapter = Field(
        default=ForecastProviderAdapter.DUMMY_SOLAR, description="Type of forecast provider adapter"
    )
    config: Optional[dict] = Field(default=None, description="Forecast provider configuration")
    external_service_id: Optional[str] = Field(default=None, description="ID of external service")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate forecast provider name."""
        v = v.strip()
        if not v:
            v = ""
        return v

    @field_validator("adapter_type")
    @classmethod
    def validate_adapter_type(cls, v: str) -> ForecastProviderAdapter:
        """Validate that adapter_type is a recognized ForecastProviderAdapter."""
        adapter_values = [adapter.value for adapter in ForecastProviderAdapter]
        if v not in adapter_values:
            raise ValueError(f"adapter_type must be one of {adapter_values}")
        return ForecastProviderAdapter(v)

    @field_validator("external_service_id")
    @classmethod
    def validate_external_service_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate that external_service_id is a valid UUID string if provided."""
        if v is not None:
            try:
                uuid.UUID(v)
            except ValueError as exc:
                raise ValueError("external_service_id must be a valid UUID string") from exc
        return v

    def to_model(self) -> ForecastProvider:
        """Convert ForecastProviderCreateSchema to a ForecastProvider domain model instance."""
        configuration: Optional[ForecastProviderConfig] = None
        if self.config:
            config_class = FORECAST_PROVIDER_CONFIG_TYPE_MAP.get(self.adapter_type, None)
            if config_class:
                configuration = cast(ForecastProviderConfig, config_class.from_dict(self.config))
        else:
            if self.adapter_type:
                # If adapter type is provided but config is not, initialize with default config
                config_class = FORECAST_PROVIDER_CONFIG_TYPE_MAP.get(self.adapter_type, None)
                if config_class:
                    configuration = cast(ForecastProviderConfig, config_class())

        return ForecastProvider(
            id=EntityId(uuid.uuid4()),
            name=self.name,
            adapter_type=self.adapter_type,
            config=configuration,
            external_service_id=EntityId(uuid.UUID(self.external_service_id)) if self.external_service_id else None,
        )

    class Config:
        """Pydantic configuration."""

        use_enum_values = True
        validate_assignment = True
        json_encoders = {
            uuid.UUID: str,
            ForecastProviderAdapter: lambda v: v.value,
        }


class ForecastProviderUpdateSchema(BaseModel):
    """Schema for updating an existing forecast provider."""

    name: str = Field(default="", description="Forecast provider name")
    config: Optional[dict] = Field(default=None, description="Forecast provider configuration")
    external_service_id: Optional[str] = Field(default=None, description="ID of external service")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate forecast provider name."""
        v = v.strip()
        if not v:
            v = ""
        return v

    @field_validator("external_service_id")
    @classmethod
    def validate_external_service_id(cls, v: Optional[str]) -> Optional[str]:
        """Validate that external_service_id is a valid UUID string if provided."""
        if v is not None:
            try:
                uuid.UUID(v)
            except ValueError as exc:
                raise ValueError("external_service_id must be a valid UUID string") from exc
        return v

    class Config:
        """Pydantic configuration."""

        use_enum_values = True
        validate_assignment = True
        json_encoders = {
            uuid.UUID: str,
        }


class ForecastProviderDummySolarConfigSchema(BaseModel):
    """Schema for Dummy Solar ForecastProviderConfig."""

    latitude: float = Field(default=41.90, description="Latitude for solar calculations")
    longitude: float = Field(default=12.49, description="Longitude for solar calculations")
    capacity_kwp: float = Field(default=0.0, ge=0, description="Solar panel capacity in kWp")
    efficiency_percent: float = Field(default=80.0, ge=0, le=100, description="Solar panel efficiency percentage")
    production_start_hour: int = Field(default=6, ge=0, le=23, description="Hour when production starts (0-23)")
    production_end_hour: int = Field(default=20, ge=0, le=23, description="Hour when production ends (0-23)")

    @field_validator("latitude")
    @classmethod
    def validate_latitude(cls, v: float) -> float:
        """Validate latitude is within valid range."""
        if not -90 <= v <= 90:
            raise ValueError("latitude must be between -90 and 90")
        return v

    @field_validator("longitude")
    @classmethod
    def validate_longitude(cls, v: float) -> float:
        """Validate longitude is within valid range."""
        if not -180 <= v <= 180:
            raise ValueError("longitude must be between -180 and 180")
        return v

    @field_validator("capacity_kwp")
    @classmethod
    def validate_capacity_kwp(cls, v: float) -> float:
        """Validate capacity is non-negative."""
        if v < 0:
            raise ValueError("capacity_kwp must be non-negative")
        return v

    @field_validator("efficiency_percent")
    @classmethod
    def validate_efficiency_percent(cls, v: float) -> float:
        """Validate efficiency is between 0 and 100."""
        if not 0 <= v <= 100:
            raise ValueError("efficiency_percent must be between 0 and 100")
        return v

    @field_validator("production_start_hour", "production_end_hour")
    @classmethod
    def validate_hour(cls, v: int) -> int:
        """Validate hour is between 0 and 23."""
        if not 0 <= v <= 23:
            raise ValueError("hour must be between 0 and 23")
        return v

    def to_model(self) -> ForecastProviderDummySolarConfig:
        """Convert schema to ForecastProviderDummySolarConfig adapter configuration model instance."""
        return ForecastProviderDummySolarConfig(
            latitude=self.latitude,
            longitude=self.longitude,
            capacity_kwp=self.capacity_kwp,
            efficiency_percent=self.efficiency_percent,
            production_start_hour=self.production_start_hour,
            production_end_hour=self.production_end_hour,
        )

    class Config:
        """Pydantic configuration."""

        use_enum_values = True
        validate_assignment = True


class ForecastProviderHomeAssistantConfigSchema(BaseModel):
    """Schema for Home Assistant ForecastProviderConfig.

    Every entity is optional, but at least one must be set.
    """

    entity_forecast_power_actual_h: str = Field(
        default="",
        description=(
            "Optional. Solar power forecast for the current hour. "
            "If empty, the current power forecast is not available."
        ),
    )
    entity_forecast_power_next_1h: str = Field(
        default="",
        description=(
            "Optional. Solar power forecast for the next hour. If empty, the next hour power forecast is not available."
        ),
    )
    entity_forecast_power_next_12h: str = Field(
        default="",
        description=(
            "Optional. Solar power forecast in 12 hours. If empty, the 12 hours power forecast is not available."
        ),
    )
    entity_forecast_power_next_24h: str = Field(
        default="",
        description=(
            "Optional. Solar power forecast in 24 hours. If empty, the 24 hours power forecast is not available."
        ),
    )
    entity_forecast_energy_actual_h: str = Field(
        default="",
        description=(
            "Optional. Solar energy forecast for the current hour. "
            "If empty, the current hour energy forecast is not available."
        ),
    )
    entity_forecast_energy_next_1h: str = Field(
        default="",
        description=(
            "Optional. Solar energy forecast for the next hour. "
            "If empty, the next hour energy forecast is not available."
        ),
    )
    entity_forecast_energy_today: str = Field(
        default="",
        description=(
            "Optional. Solar energy forecast for today. If empty, the daily energy forecast is not available."
        ),
    )
    entity_forecast_energy_tomorrow: str = Field(
        default="",
        description=(
            "Optional. Solar energy forecast for tomorrow. If empty, the forecast for tomorrow is not available."
        ),
    )
    entity_forecast_energy_remaining_today: str = Field(
        default="",
        description=(
            "Optional. Solar energy still expected today. If empty, the remaining energy for today is not available."
        ),
    )
    unit_forecast_power_actual_h: str = Field(default="W", description="Power forecast actual hour unit")
    unit_forecast_power_next_1h: str = Field(default="W", description="Power forecast next 1h unit")
    unit_forecast_power_next_12h: str = Field(default="W", description="Power forecast next 12h unit")
    unit_forecast_power_next_24h: str = Field(default="W", description="Power forecast next 24h unit")
    unit_forecast_energy_actual_h: str = Field(default="kWh", description="Energy forecast actual hour unit")
    unit_forecast_energy_next_1h: str = Field(default="kWh", description="Energy forecast next 1h unit")
    unit_forecast_energy_today: str = Field(default="kWh", description="Energy forecast today unit")
    unit_forecast_energy_tomorrow: str = Field(default="kWh", description="Energy forecast tomorrow unit")
    unit_forecast_energy_remaining_today: str = Field(default="kWh", description="Energy forecast remaining today unit")

    def to_model(self) -> ForecastProviderHomeAssistantConfig:
        """Convert schema to ForecastProviderHomeAssistantConfig adapter configuration model instance."""
        return ForecastProviderHomeAssistantConfig(
            entity_forecast_power_actual_h=self.entity_forecast_power_actual_h,
            entity_forecast_power_next_1h=self.entity_forecast_power_next_1h,
            entity_forecast_power_next_12h=self.entity_forecast_power_next_12h,
            entity_forecast_power_next_24h=self.entity_forecast_power_next_24h,
            entity_forecast_energy_actual_h=self.entity_forecast_energy_actual_h,
            entity_forecast_energy_next_1h=self.entity_forecast_energy_next_1h,
            entity_forecast_energy_today=self.entity_forecast_energy_today,
            entity_forecast_energy_tomorrow=self.entity_forecast_energy_tomorrow,
            entity_forecast_energy_remaining_today=self.entity_forecast_energy_remaining_today,
            unit_forecast_power_actual_h=self.unit_forecast_power_actual_h,
            unit_forecast_power_next_1h=self.unit_forecast_power_next_1h,
            unit_forecast_power_next_12h=self.unit_forecast_power_next_12h,
            unit_forecast_power_next_24h=self.unit_forecast_power_next_24h,
            unit_forecast_energy_actual_h=self.unit_forecast_energy_actual_h,
            unit_forecast_energy_next_1h=self.unit_forecast_energy_next_1h,
            unit_forecast_energy_today=self.unit_forecast_energy_today,
            unit_forecast_energy_tomorrow=self.unit_forecast_energy_tomorrow,
            unit_forecast_energy_remaining_today=self.unit_forecast_energy_remaining_today,
        )

    class Config:
        """Pydantic configuration."""

        use_enum_values = True
        validate_assignment = True


FORECAST_PROVIDER_CONFIG_SCHEMA_MAP: Dict[
    type[ForecastProviderConfig],
    Union[type[ForecastProviderDummySolarConfigSchema], type[ForecastProviderHomeAssistantConfigSchema]],
] = {
    ForecastProviderDummySolarConfig: ForecastProviderDummySolarConfigSchema,
    ForecastProviderHomeAssistantConfig: ForecastProviderHomeAssistantConfigSchema,
}


class ForecastProviderConfigSuggestionSchema(BaseModel):
    """A forecast provider configuration filled in from an integration of the external service."""

    integration: str = Field(..., description="Integration the configuration comes from (e.g. forecast_solar)")
    integration_name: str = Field(..., description="Human readable name of the integration (e.g. Forecast.Solar)")
    entry_id: str = Field(..., description="Configured instance of the integration (e.g. one solar plane)")
    title: str = Field(..., description="Name of the configured instance, as set in the external service")
    config: Dict[str, str] = Field(..., description="Configuration fields filled in: entity ids and their units")
    missing_fields: List[str] = Field(
        default_factory=list, description="Entity fields the integration instance did not provide"
    )

    @classmethod
    def from_model(cls, suggestion: ForecastConfigSuggestion) -> "ForecastProviderConfigSuggestionSchema":
        """Create schema from a ForecastConfigSuggestion."""
        return cls(
            integration=suggestion.integration,
            integration_name=suggestion.integration_name,
            entry_id=suggestion.entry_id,
            title=suggestion.title,
            config=dict(suggestion.config),
            missing_fields=list(suggestion.missing_fields),
        )
