"""
The Home Assistant API Infrastructure External Service Adapter

States, services and history go through the REST API. The entity registry
(which integration provides each entity) is only available through the
WebSocket API, opened on demand for that.

https://github.com/home-assistant/architecture/discussions/1074#discussioncomment-9196867

and

https://github.com/home-assistant/developers.home-assistant/pull/2150
"""

import asyncio
import math  # For isnan
import time
from typing import Dict, List, Optional, Tuple

from homeassistant_api import AsyncClient, AsyncDomain, AsyncEntity, AsyncWebsocketClient, History
from homeassistant_api.errors import (
    EndpointNotFoundError,
    HomeassistantAPIError,
    RequestError,
    RequestTimeoutError,
    UnauthorizedError,
)
from niquests import AsyncSession
from niquests.exceptions import RequestException as TransportError

from edge_mining.adapters.infrastructure.homeassistant.models import EntityHistory, HistoryDataPoint
from edge_mining.adapters.infrastructure.homeassistant.utils import (
    STATE_SERVICE_MAP,
    SWITCH_STATE_MAP,
    SwitchDomain,
    TurnService,
)
from edge_mining.domain.common import Percentage, Timestamp, WattHours, Watts
from edge_mining.shared.adapter_configs.external_services import (
    ExternalServiceHomeAssistantConfig,
)
from edge_mining.shared.external_services.common import ExternalServiceAdapter
from edge_mining.shared.external_services.exceptions import (
    ExternalServiceConfigurationError,
    ExternalServiceError,
)
from edge_mining.shared.external_services.ports import ExternalServicePort
from edge_mining.shared.external_services.value_objects import (
    ExternalServiceEntity,
    ExternalServiceIntegrationEntry,
)
from edge_mining.shared.interfaces.config import ExternalServiceConfig
from edge_mining.shared.interfaces.factories import ExternalServiceFactory
from edge_mining.shared.logging.port import LoggerPort


# Entity registry reads over the WebSocket API.
REGISTRY_TIMEOUT_SECONDS = 10.0
REGISTRY_CACHE_SECONDS = 60.0

# entity_id -> (integration, key, config_entry_id)
RegistryIndex = Dict[str, Tuple[str, Optional[str], Optional[str]]]


class ServiceHomeAssistantAPI(ExternalServicePort):
    """
    Use Home Assistant instance via its REST API as external service.

    Requires careful configuration of HA parameters in the .env file.
    """

    def __init__(self, api_url: str, token: str, logger: Optional[LoggerPort]):
        super().__init__(external_service_type=ExternalServiceAdapter.HOME_ASSISTANT_API)
        self.logger = logger

        if not api_url or not token:
            raise ValueError("Home Assistant URL and Token are required.")

        # Remove final slash if present
        api_url = api_url.rstrip("/")

        self.api_url = f"{api_url}/api"
        self.token = token

        self.client: Optional[AsyncClient] = None
        self._session: Optional[AsyncSession] = None

        # Last entity registry read: (monotonic time, index, integration entries)
        self._registry_cache: Optional[Tuple[float, RegistryIndex, List[ExternalServiceIntegrationEntry]]] = None

    async def connect(self) -> None:
        """Connect to the Home Assistant API."""
        if self.logger:
            self.logger.info(f"Initializing HomeAssistantAPI for {self.api_url}")

        # Initialize Home Assistant client
        try:
            # The session is owned here so that it can be closed on disconnect.
            self._session = AsyncSession()
            self.client = AsyncClient(self.api_url, self.token, session=self._session)

            # Test connection during initialization (optional but recommended)
            await self.client.get_config()
            if self.logger:
                self.logger.info("Successfully connected to Home Assistant API.")
        except UnauthorizedError:
            self.client = None
            if self.logger:
                self.logger.error(
                    "Home Assistant API authentication failed during connection. "
                    "Please verify your access token is valid."
                )
        except (RequestError, HomeassistantAPIError) as e:
            self.client = None
            if self.logger:
                self.logger.error(f"Home Assistant API error during connection: {e}")
        except TransportError:
            self.client = None
            if self.logger:
                self.logger.warning(
                    f"Home Assistant is unreachable at {self.api_url}. The service will be marked as disconnected."
                )
        except Exception as e:
            self.client = None
            if self.logger:
                self.logger.error(f"An unexpected error occurred connecting to Home Assistant: {e}")

        # A failed connection leaves no client: release its session too.
        if self.client is None and self._session is not None:
            try:
                await self._session.close()
            except Exception:
                pass
            self._session = None

    async def disconnect(self) -> None:
        """Disconnect from the Home Assistant API."""
        if self.logger:
            self.logger.info("Disconnecting from Home Assistant API.")

        if self._session:
            try:
                await self._session.close()
            except Exception:
                pass
        self._session = None
        self.client = None
        self._registry_cache = None

    async def is_connected(self) -> bool:
        """Check if the external service is connected."""
        if not self.client:
            if self.logger:
                self.logger.error("Home Assistant client is not connected.")
            return False

        try:
            await self.client.get_config()
            if self.logger:
                self.logger.info("Successfully connected to Home Assistant API.")
            return True
        except (Exception, HomeassistantAPIError) as e:
            if self.logger:
                self.logger.error(f"Home Assistant API connection check failed: {e}")
            return False

    async def list_entities(self) -> List[ExternalServiceEntity]:
        """List all the entities available in Home Assistant, sorted by entity ID."""
        if not self.client:
            raise ExternalServiceError("Home Assistant is not connected.")

        try:
            states = await self.client.get_states()
        except Exception as e:
            if self.logger:
                self.logger.error(f"Failed to list Home Assistant entities: {e}")
            raise ExternalServiceError("Unable to retrieve the entities from Home Assistant.") from e

        registry, _ = await self._read_registry()

        entities = []
        for state in states:
            integration, key, config_entry_id = registry.get(state.entity_id, (None, None, None))
            entities.append(
                ExternalServiceEntity(
                    entity_id=state.entity_id,
                    name=str(state.attributes.get("friendly_name") or state.entity_id),
                    unit=state.attributes.get("unit_of_measurement"),
                    integration=integration,
                    key=key,
                    config_entry_id=config_entry_id,
                )
            )
        return sorted(entities, key=lambda entity: entity.entity_id)

    async def list_integration_entries(self) -> List[ExternalServiceIntegrationEntry]:
        """List the configured integration instances (config entries) of Home Assistant."""
        if not self.client:
            raise ExternalServiceError("Home Assistant is not connected.")

        _, entries = await self._read_registry()
        return entries

    async def _read_registry(self) -> Tuple[RegistryIndex, List[ExternalServiceIntegrationEntry]]:
        """Read the entity registry and the config entries over the WebSocket API.

        The result is cached for a short time, since forms ask for it repeatedly.
        When the WebSocket API cannot be used, nothing is known about the
        integrations: empty results are returned and the caller carries on.
        """
        now = time.monotonic()
        if self._registry_cache and now - self._registry_cache[0] < REGISTRY_CACHE_SECONDS:
            return self._registry_cache[1], self._registry_cache[2]

        try:
            registry, entries = await asyncio.wait_for(self._fetch_registry(), timeout=REGISTRY_TIMEOUT_SECONDS)
        except Exception as e:
            if self.logger:
                self.logger.warning(f"Home Assistant entity registry unavailable, integrations not detected: {e}")
            registry, entries = {}, []

        self._registry_cache = (now, registry, entries)
        return registry, entries

    async def _fetch_registry(self) -> Tuple[RegistryIndex, List[ExternalServiceIntegrationEntry]]:
        """Open a WebSocket connection, read the registry and the config entries, close it."""
        async with AsyncWebsocketClient(f"{self.api_url}/websocket", self.token) as ws:
            registry_entries = await ws.list_entity_registry()
            config_entries = await ws.get_config_entries()

        registry: RegistryIndex = {
            entry.entity_id: (entry.platform, entry.translation_key, entry.config_entry_id)
            for entry in registry_entries
        }
        entries = [
            ExternalServiceIntegrationEntry(entry_id=entry.entry_id, integration=entry.domain, title=entry.title)
            for entry in config_entries
        ]
        return registry, entries

    async def get_entity_state(self, entity_id: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
        """Safely retrieves the state and unit of an entity."""
        if not entity_id:
            return None, None
        if not self.client:
            if self.logger:
                self.logger.error("Home Assistant client is not initialized.")
            return None, None
        try:
            entity: Optional[AsyncEntity] = await self.client.get_entity(entity_id=entity_id)
            if not entity:
                if self.logger:
                    self.logger.warning(f"Home Assistant entity '{entity_id}' not found.")
                return None, None
            # Check if state is unavailable or unknown
            state = entity.state.state  # The actual value as a string
            if state is None or state.lower() in ["unavailable", "unknown"]:
                if self.logger:
                    self.logger.warning(f"Home Assistant entity '{entity_id}' is unavailable or unknown.")
                return None, None

            unit = entity.state.attributes.get("unit_of_measurement")
            if self.logger:
                self.logger.debug(f"Fetched HA entity '{entity_id}': State='{state}', Unit='{unit}'")
            return state, unit
        except EndpointNotFoundError:
            if self.logger:
                self.logger.error(
                    f"Home Assistant entity '{entity_id}' does not exist. "
                    "Please verify the entity ID is correct in your configuration."
                )
            return None, None
        except UnauthorizedError:
            if self.logger:
                self.logger.error("Home Assistant API authentication failed. Please verify your access token is valid.")
            return None, None
        except RequestTimeoutError:
            if self.logger:
                self.logger.error(
                    f"Home Assistant API request timed out while fetching entity '{entity_id}'. "
                    "The server may be overloaded or unreachable."
                )
            return None, None
        except (RequestError, HomeassistantAPIError) as e:
            if self.logger:
                self.logger.error(f"Home Assistant API error while fetching entity '{entity_id}': {e}")
            return None, None
        except Exception as e:
            if self.logger:
                self.logger.error(f"Unexpected error getting Home Assistant entity '{entity_id}': {e}")
            return None, None

    async def set_entity_state(self, entity_id: Optional[str], state: str) -> bool:
        """Sets the state of an entity."""
        if not entity_id:
            return False
        if not self.client:
            if self.logger:
                self.logger.error("Home Assistant client is not initialized.")
            return False

        try:
            # Home Assistant does not allow setting state directly via the API for most entities.
            # Instead, a common method is typically call a service.

            # Get the entity domain (e.g., 'switch', 'light') from the entity_id
            domain_str = entity_id.split(".")[0]

            switchable_domains = [s.value for s in SwitchDomain]
            if domain_str not in switchable_domains:
                if self.logger:
                    self.logger.error(f"Setting state for domain '{domain_str}' is not supported.")
                return False

            state = state.lower()
            if state not in STATE_SERVICE_MAP:
                if self.logger:
                    self.logger.error(
                        f"Invalid state '{state}' for entity '{entity_id}'. "
                        f"Must be one of {list(STATE_SERVICE_MAP.keys())}."
                    )
                return False

            # Get the domain object
            domain: Optional[AsyncDomain] = await self.client.get_domain(domain_str)
            if not domain:
                if self.logger:
                    self.logger.error(f"Home Assistant domain '{domain_str}' not found.")
                return False

            turn_service: TurnService = STATE_SERVICE_MAP[state]

            if turn_service.value not in domain.services:
                if self.logger:
                    self.logger.error(f"Service '{turn_service.value}' not available for domain '{domain_str}'.")
                return False

            # Call the service to change the state
            await self.client.trigger_service(domain=domain_str, service=turn_service.value, entity_id=entity_id)

            if self.logger:
                self.logger.debug(
                    f"Request to set HA entity '{entity_id}' to state '{state}' via service '{turn_service}'."
                )

            # Due to async nature of HA, we may not get the updated state immediately and this check may fail
            # even if the command was successful, so we need to wait a bit to get the updated state
            await asyncio.sleep(1)  # Wait a moment for the state to update
            current_state_str, _ = await self.get_entity_state(entity_id)
            current_state_str = current_state_str.lower() if current_state_str else ""
            current_state_value: Optional[bool] = SWITCH_STATE_MAP.get(current_state_str, None)
            desired_state_value: Optional[bool] = SWITCH_STATE_MAP.get(state, None)

            if current_state_value is not None and desired_state_value is not None:
                if current_state_value != desired_state_value:
                    if self.logger:
                        self.logger.error(
                            f"Failed to set Home Assistant entity '{entity_id}' to state '{state}'. "
                            f"Current state is '{current_state_value}'."
                        )
                    return False

            if self.logger:
                self.logger.debug(f"Successfully set HA entity '{entity_id}' to state '{state}'.")

            return True
        except EndpointNotFoundError:
            if self.logger:
                self.logger.error(
                    f"Home Assistant entity '{entity_id}' does not exist. "
                    "Please verify the entity ID is correct in your configuration."
                )
            return False
        except UnauthorizedError:
            if self.logger:
                self.logger.error("Home Assistant API authentication failed. Please verify your access token is valid.")
            return False
        except RequestTimeoutError:
            if self.logger:
                self.logger.error(
                    f"Home Assistant API request timed out while setting entity '{entity_id}'. "
                    "The server may be overloaded or unreachable."
                )
            return False
        except (RequestError, HomeassistantAPIError) as e:
            if self.logger:
                self.logger.error(f"Home Assistant API error while setting entity '{entity_id}': {e}")
            return False
        except Exception as e:
            if self.logger:
                self.logger.error(f"Unexpected error setting Home Assistant entity '{entity_id}': {e}")
            return False

    async def set_fan_percentage(self, entity_id: str, percentage: int) -> bool:
        """Sets the speed of a fan entity as a percentage (0-100)."""
        if not self.client:
            if self.logger:
                self.logger.error("Home Assistant client is not initialized.")
            return False
        try:
            await self.client.trigger_service(
                domain="fan",
                service="set_percentage",
                entity_id=entity_id,
                percentage=max(0, min(100, percentage)),
            )
            if self.logger:
                self.logger.debug(f"Set HA fan '{entity_id}' to {percentage}%.")
            return True
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error setting speed of Home Assistant fan '{entity_id}': {e}")
            return False

    async def get_entity_history(self, entity_id: str, start: Timestamp, end: Timestamp) -> Optional[EntityHistory]:
        """Retrieves the history of a Home Assistant entity."""
        if self.logger:
            self.logger.debug(f"Fetching history for entity '{entity_id}' from {start} to {end}...")

        if not entity_id:
            if self.logger:
                self.logger.debug("No entity_id provided for history fetch.")
            return None

        if not self.client:
            if self.logger:
                self.logger.error("Home Assistant client is not initialized.")
            return None

        # The library URL-encodes the timestamps and reads naive datetimes as
        # local time, so they are passed as timezone-aware UTC datetimes.
        from datetime import timezone as _tz

        _start = start.astimezone(_tz.utc) if start.tzinfo else start.replace(tzinfo=_tz.utc)
        _end = end.astimezone(_tz.utc) if end.tzinfo else end.replace(tzinfo=_tz.utc)

        try:
            entity: Optional[AsyncEntity] = await self.client.get_entity(entity_id=entity_id)

            if not entity:
                if self.logger:
                    self.logger.warning(f"Home Assistant entity '{entity_id}' not found.")
                return None

            history_for_entity: Optional[History] = None
            async for history in self.client.get_entity_histories((entity,), _start, _end):
                history_for_entity = history
                break

            if not history_for_entity:
                if self.logger:
                    self.logger.debug(f"No history found for entity '{entity_id}'.")
                return None

            if self.logger:
                self.logger.debug(
                    f"Retrieved history for entity '{entity_id}' with {len(history_for_entity.states)} entries."
                )

            # history_for_entity.states is a tuple of State objects.
            # We iterate over it to create a list of HistoryDataPoint objects.
            data_points: List[HistoryDataPoint] = []
            for state in history_for_entity.states:
                if state.last_updated is None:
                    if self.logger:
                        self.logger.warning(
                            f"State entry for entity '{entity_id}' has no 'last_updated' timestamp. Skipping entry."
                        )
                    continue

                data_points.append(
                    HistoryDataPoint(
                        timestamp=Timestamp(state.last_updated),
                        value=state.state,
                        unit=state.attributes.get("unit_of_measurement", ""),
                    )
                )

            if self.logger:
                self.logger.debug(
                    f"Retrieved and processed {len(data_points)} history entries for entity '{entity_id}'."
                )

            entity_history = EntityHistory(entity_id=entity_id, history=data_points)
            entity_history.sort_by_timestamp()

            return entity_history
        except Exception as e:
            if self.logger:
                self.logger.error(f"Error fetching history for entity '{entity_id}': {e}")
            return None

    def parse_power(
        self,
        state: Optional[str],
        configured_unit: str,
        entity_id_for_log: str,
    ) -> Optional[Watts]:
        """Parses state string to Watts, handling units (W/kW) and errors."""
        if state is None:
            return None
        try:
            value = float(state)
            if math.isnan(value):
                if self.logger:
                    self.logger.warning(
                        f"Parsed NaN value for entity '{entity_id_for_log}', state='{state}'. Treating as missing."
                    )
                return None
            if configured_unit.lower() == "kw":
                value *= 1000  # Convert kW to W
            elif configured_unit.lower() != "w":
                if self.logger:
                    self.logger.warning(
                        f"Unsupported unit '{configured_unit}' "
                        f"configured for entity '{entity_id_for_log}'. "
                        f"Assuming Watts."
                    )

            return Watts(value)
        except (ValueError, TypeError) as e:
            if self.logger:
                self.logger.error(
                    f"Could not parse power value for entity '{entity_id_for_log}' from state='{state}': {e}"
                )
            return None

    def parse_energy(
        self,
        state: Optional[str],
        configured_unit: str,
        entity_id_for_log: str,
    ) -> Optional[WattHours]:
        """Parses state string to Watt Hours, handling units (Wh/kWh) and errors."""
        if state is None:
            return None
        try:
            value = float(state)
            if math.isnan(value):
                if self.logger:
                    self.logger.warning(
                        f"Parsed NaN value for entity '{entity_id_for_log}', state='{state}'. Treating as missing."
                    )
                return None
            if configured_unit.lower() == "kwh":
                value *= 1000  # Convert kWh to Wh
            elif configured_unit.lower() != "wh":
                if self.logger:
                    self.logger.warning(
                        f"Unsupported unit '{configured_unit}' "
                        f"configured for entity '{entity_id_for_log}'. "
                        f"Assuming WattHours."
                    )

            return WattHours(value)
        except (ValueError, TypeError) as e:
            if self.logger:
                self.logger.error(
                    f"Could not parse energy value for entity '{entity_id_for_log}' from state='{state}': {e}"
                )
            return None

    def parse_percentage(self, state: Optional[str], entity_id_for_log: str) -> Optional[Percentage]:
        """Parses state string to Percentage, handling errors."""
        if state is None:
            return None
        try:
            value = float(state)
            if math.isnan(value):
                if self.logger:
                    self.logger.warning(
                        f"Parsed NaN value for entity '{entity_id_for_log}', state='{state}'. Treating as missing."
                    )
                return None
            return Percentage(max(0.0, min(100.0, value)))  # Clamp between 0 and 100
        except (ValueError, TypeError) as e:
            if self.logger:
                self.logger.error(
                    f"Could not parse percentage value for entity '{entity_id_for_log}' from state='{state}': {e}"
                )
            return None

    def parse_bool(self, state: Optional[str], entity_id_for_log: str) -> Optional[bool]:
        """Parses state string to boolean, handling errors."""
        if state is None:
            return None
        try:
            state_lower = state.lower()
            if state_lower in ["on", "true", "1"]:
                return True
            elif state_lower in ["off", "false", "0"]:
                return False
            elif state_lower in ["unavailable", "unknown"]:
                return None
            else:
                if self.logger:
                    self.logger.warning(
                        f"Could not parse boolean value for entity '{entity_id_for_log}' from state='{state}'."
                    )
                return None
        except Exception as e:
            if self.logger:
                self.logger.error(
                    f"Unexpected error parsing boolean value for entity '{entity_id_for_log}' from state='{state}': {e}"
                )
            return None


class ServiceHomeAssistantAPIFactory(ExternalServiceFactory):
    """
    Creates a factory for Home Assistant API External Service.

    This factory aims to simplifying the building of Home Assistant API.
    """

    def create(self, config: Optional[ExternalServiceConfig], logger: Optional[LoggerPort]) -> ExternalServicePort:
        """Create an Home Assistant API Service"""

        if not config:
            raise ExternalServiceConfigurationError("Configuration is required for Home Assistant API service.")

        if not isinstance(config, ExternalServiceHomeAssistantConfig):
            raise ExternalServiceError("Invalid configuration type for Home Assistant API service.")

        # Get the config from the external service config
        external_service_ha_config: ExternalServiceHomeAssistantConfig = config

        if external_service_ha_config.url is None:
            raise ExternalServiceConfigurationError("URL is required for Home Assistant API service.")

        if external_service_ha_config.token is None:
            raise ExternalServiceConfigurationError("Token is required for Home Assistant API service.")

        return ServiceHomeAssistantAPI(
            api_url=external_service_ha_config.url,
            token=external_service_ha_config.token,
            logger=logger,
        )
