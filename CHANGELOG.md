# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- **Automations of the miners in the UI** (#92): the hooks run before or after the actions on a miner can be managed from the Miners page.
  - Each miner card has an Automations button with the number of enabled automations, highlighted when the last run of one did not succeed.
  - The Automations modal lists them with a summary of trigger and steps, an enable toggle, the last run with the outcome of each step, a dry run, edit and delete.
  - The editor sets the phase, the actions, the origin (with optional optimization unit and policy) and the ordered steps, each showing only its own fields. Abort is offered only before the action, the longest duration is shown against the 10 minute limit, and steps needing a feature the miner lacks are flagged.
  - The backend keeps the last run of each hook (when, which action, the outcome of each step, aborted or cancelled), stored in the new `last_run` column and returned by the hooks API; dry runs are not recorded. New endpoint `GET /api/v1/miner-hooks` lists the hooks of every miner.
- **Pre and post actions on miners** (#90): hooks run steps before or after the actions on a miner, manual or automatic.
  - A hook belongs to one miner and reacts to chosen actions (start, stop, pause, resume, power on, power off), before or after them, for manual actions, automatic ones or both; an automatic origin can be restricted to an optimization unit or a policy.
  - Steps: external fan on, off or speed, on whatever controller provides the feature; a notification; a fixed wait; a wait until a reading (inlet or outlet temperature, external fan speed, power) meets a threshold, with a timeout. Each step can be delayed and either continue or, before the action, abort it.
  - Steps before the action run before the commands to the miner, while no other action can run on it, and can take 10 minutes at most. An aborted action is reported as failed with the reason.
  - Steps after the action run only when it succeeded and changed something. A new action on the same miner cancels the steps still waiting. Steps waiting to run are kept in memory only: a restart drops them.
  - Turning off a fan can be skipped while another running miner uses the same controller.
  - New endpoints `GET` and `POST /api/v1/miners/{miner_id}/hooks`, `GET`, `PUT` and `DELETE /api/v1/miner-hooks/{hook_id}`, and `POST /api/v1/miner-hooks/{hook_id}/dry-run` to check a hook without commanding the devices. Each execution publishes `MinerActionHookExecutedEvent`.
  - Hooks are stored in the new `miner_action_hooks` table, created by a database migration, and removed with their miner.
- **Home Assistant miner controller with configurable features** (#84): a controller whose configuration maps each miner feature to a Home Assistant entity, so the devices around a miner can be attached to it: the smart plug powering it, a plug or fan entity driving an external fan, temperature sensors in the intake and exhaust air flow.
  - Supported features: power control, power status, power consumption, external fan control, external fan speed, inlet and outlet temperature. The controller provides only the features mapped in its configuration, and the features of the miners using it are updated when the mapping changes.
  - The unit of each value can be set, otherwise the one reported by Home Assistant is used.
  - The external fan control port can now turn the fan on and off and read whether it is on, besides setting its speed. With a fan entity the speed is sent as a percentage; with a plug or switch the fan turns off at 0 and on above 0.
  - The controller form lists the mapped features, one row each with its entity, with entity suggestions from the linked Home Assistant service.
- **Separate power and mining status** (#78): the miner status no longer comes from a single feature shared by the firmware and the smart plug.
  - `status_monitoring` is replaced by `power_status_monitoring` (on / off, from a smart plug) and `mining_status_monitoring` (mining / paused, from the miner firmware).
  - The miner state snapshot now reports `power_status` and `mining_status`, also available as `miner_state.power_status` and `miner_state.mining_status` in rule conditions. The overall `status` is derived from them: off when the plug is off (the firmware is not even asked), on when mining, the new `paused` state when powered but not mining, unknown otherwise. A plug alone still reports on when powered.
  - New endpoints `POST /api/v1/miners/{miner_id}/mining/pause`, `/mining/resume`, `/power/on` and `/power/off`. The miner card shows the two statuses and offers pause and power buttons when the miner has mining control or power control.
  - Existing `status_monitoring` features are removed at startup by the unknown feature cleanup, and the new features are added back from the controllers by the feature reconciliation, enabled with default priority: priorities set on the old feature must be set again.
- **Forecast entities from Home Assistant integrations** (#70): the Home Assistant forecast provider can be filled in from the forecast integrations installed in Home Assistant, starting with Forecast.Solar.
  - The Home Assistant service reads the entity registry and the config entries over the WebSocket API, opened only on demand and cached for a minute. If the WebSocket API is unavailable nothing is detected and everything else works as before.
  - The external service entities endpoint now reports, when known, the integration of each entity, its key within the integration and its config entry.
  - New endpoint `GET /api/v1/forecast-providers/types/{adapter_type}/suggested-configs?external_service_id=...`: one ready-made configuration per Forecast.Solar plane, with the entity of each forecast field matched by its integration key (so renamed or translated entity ids still match) and the unit of measure taken from the entity.
- **Home Mining Italia performance tracker**: current and 24h average hashrate and per-worker statistics from the [Home Mining Italia](https://solo.homeminingitalia.org) solo pool. Only the Bitcoin address is required (#64).
- **Fallback between miner controllers** (#74): when several enabled controllers provide the same miner feature, they are now tried in priority order. If the controller with the highest priority raises an error or gives no answer (no value, unknown status, empty list, or a control action reporting failure), the next one is used. With a single controller nothing changes; when every controller fails, the answer or the error of the first one is returned as before. A warning is logged when a fallback controller answers.
- **Live state of an energy source** (#72): new endpoint `GET /api/v1/energy-sources/{source_id}/state` reads production, consumption, battery and grid directly from the energy monitor of the source, without involving miners or optimization units. It answers 404 for an unknown source, 409 when the source has no energy monitor and 503 when the monitor cannot be read.

### Changed

- **Failed miner actions answer with their reason** (#90): the start, stop, pause, resume and power endpoints now append the reason an action failed to the error detail, for example when a step before the action aborted it.
- **Single entry point for miner actions** (#86): manual actions (API and CLI) and the decisions of the optimization units now run through the same use case and the same execution logic.
  - How an action is executed is decided in one place: start powers the miner on when the plug is off, otherwise resumes mining through the firmware and falls back to powering it on if the firmware fails; stop pauses mining when possible, otherwise powers the miner off. Starts decided by the optimizer gain the fallback to power on.
  - An action on a miner already in the requested state does nothing and is reported as skipped.
  - One action at a time per miner: a request on a miner with an action in progress answers HTTP 409, and the optimizer skips that miner until its next run.
  - The status after an action is read from the controllers, also for manual actions.
  - New `MinerActionCompletedEvent` with the action, its origin (manual or optimization unit and policy), the outcome, the steps sent and the status before and after. `MinerStateChangedEvent` is still published when the miner changed state.
  - Notifications are sent by a handler of the new event, for successes and failures, with the same messages for every origin: to the notifiers of the optimization unit that decided the action, or of every unit the miner belongs to for a manual action.
- **Generic socket controller replaced by the Home Assistant controller** (#84): the `generic_socket_home_assistant_api` controller type is removed. A database migration converts existing socket controllers into Home Assistant controllers mapping power control and power status to the switch entity and power consumption to the power entity, keeping their IDs, so the miner features and their priorities are preserved. No manual step is needed.
- **Start and stop of a miner** (#78): start powers the miner on when the plug is off, otherwise resumes mining through the firmware; stop pauses mining through the firmware when possible, leaving the miner powered, otherwise powers it off, and does nothing when the plug is already off. The optimizer powers a miner on before starting it when its plug is off, and can now drive a miner with power control only. Start rules are also evaluated when the miner is paused.
- **Home Assistant client upgraded to `homeassistant_api` 6.2.0**, which also provides the WebSocket API (entity registry, config entries) for future features. The Home Assistant service now uses the library's `AsyncClient` and owns its HTTP session, closing it on disconnect and after a failed connection. `aiohttp`, used directly by the pool performance trackers, is now declared as a dependency instead of being installed only as a dependency of the old library (#68).

### Fixed

- **Failed miner actions reported in the UI** (#88): a failed start, pause or power action on the Miners page now shows an error toast with the reason sent by the backend, instead of failing silently. The action buttons of the miner card are enabled again when the request completes, also after a failure or an action that leaves the status unchanged, instead of staying disabled until the page is reloaded. After a successful action the miner state is refreshed.
- **The UI no longer hangs when a miner is unreachable** (#83). A single status request of an unreachable pyasic miner took 20 seconds or more. The settings page asked again every 2 seconds without waiting for the previous answer, so requests piled up and blocked the browser's other calls to the backend.
  - The pyasic controller probes an unreachable miner at most once every 30 seconds. Until then every feature call answers immediately with no value. Concurrent calls share a single probe, and the failure is logged once per probe instead of once per feature call.
  - The frontend sends at most one status request at a time for each miner. The miners settings page starts the next round only when the previous one has finished, every 5 seconds, and pauses while the browser tab is hidden.
- Rule conditions on enum fields, such as `miner_state.status`, now compare by value: `miner_state.status eq "on"` matches a running miner, where before `eq` and `in` never matched and `ne` and `not_in` always did. String enum values are compared ignoring case, so `"ERROR"` and `"error"` both match (#80).
- The decisional context of an optimization unit without miners or without an energy source no longer fails with a 500 error (#62).
- Deleting a miner now also removes it from the optimization units that target it, instead of leaving a dangling reference (#60).
- Home Assistant history requests now use the right time window: the start and end were sent as naive UTC times, which Home Assistant reads in its own timezone, so the window was shifted by the timezone offset (one hour in Italy in winter) (#68).
- **Max hashrate detection** (#74): reading the limits of a miner now asks the controller that provides the max hashrate detection feature, instead of the one providing hashrate monitoring.
- The up and down buttons in the miner form now change the priority of a feature even when its controllers have equal priorities (#66).
- The Home Assistant forecast provider now accepts a partial entity configuration: it requires at least one forecast entity instead of always requiring the current-hour power and energy entities, and rejects a configuration with no entities at all (#56).
- Home Assistant forecast providers can no longer be saved without any entity: the form asks for at least one forecast entity and explains that each one is optional, and the API rejects such a configuration with a 400 error (also when editing, which previously returned a 500) instead of saving a provider that fails at runtime (#31).

## [Pre-Release Rev4] - 2026-12-03

### Added

- **Home Assistant entity autocomplete**: entity fields in the configuration forms now suggest the entities available in the linked Home Assistant service, searchable by friendly name or entity ID. Choosing an entity also sets the paired unit of measure when supported, and manual entry is still possible. Backed by the new `GET /external-services/{service_id}/entities` endpoint (#58).
- **System settings management** — timezone, location (latitude/longitude) and the optimization scheduler interval are now user-editable from the app instead of environment variables (#54):
  - `SystemConfiguration` value object and typed `ConfigurationService.get_system_configuration()` / `update_system_configuration()`, persisted through the existing settings store
  - REST endpoints `GET` / `PUT /api/v1/system/settings`
  - New "System" settings page in the frontend, with the timezone list sourced from the browser and an interactive dark map (Leaflet) to pick the location by dragging a marker or clicking, using the Edge Mining logo as the marker
  - Changes are applied at runtime without a restart: a `SystemConfigurationUpdated` event refreshes the application timezone and the Sun-calculation location, and reschedules the evaluation job with the new interval
- Global Home Assistant connection status indicator in the bottom bar, always visible: green when connected, red when disconnected or not configured. Clicking it opens a popover with the per-service status detail and a button to jump straight to the Home Assistant settings (the External Services page lands pre-filtered on the relevant adapter) (#20).
- Unit-of-measure fields in configuration forms are now selected through a segmented control (e.g. `W` / `kW` / `MW`, `Wh` / `kWh` / `MWh`, `GH/s` / `TH/s` / `PH/s`) instead of a free-text input, preventing inconsistent or invalid values. The available options are inferred automatically from each field, so the control applies to every configuration form (#18).
- Home Assistant entity fields now show a selectable entity-domain prefix (e.g. `sensor.`, `switch.`) as a dropdown next to the input, so the user only types the entity object id. The domain defaults to the one derived from the field's value/default/name and can be overridden, with the prefix now enabled on Forecast Provider and Miner Controller forms too (handling controllers that mix `switch.` and `sensor.` entities) (#39).
- **Additive history backfill on manual collection**: a manual per-device collection now re-fetches the whole requested look-back window from the provider and merges it into the store (de-duplicated by the `(device_id, timestamp)` primary key), filling internal gaps without dropping existing data. Previously it only ingested incrementally from the last stored point, ignoring `lookback_hours`. `EnergyLoadHistoryProviderPort.get_power_points` gains a `force_refresh` flag; the scheduled collection stays incremental (`ports.py`, `home_assistant_api_history.py`, `home_load_history_service.py`).
- **Forecast retrain after manual collection**: the device history modal prompts the user to retrain the device's forecast model with the freshly collected data, triggering per-device training and refreshing the forecast on success (frontend).
- **Training outcome reporting** (`LoadTrainingResult` value object in `domain/home_load/value_objects.py`): `train_device` now reports whether a model was actually `trained` (with best adapter, MAE and sample count), `skipped` (with reason, e.g. insufficient history) or `failed`. The `training/trigger` endpoint surfaces the outcome and the UI shows a status toast, instead of always reporting a generic "completed".
- **Miner controller connection test** (`edge_mining/adapters/domain/miner/`):
  - New `POST /miner-controllers/test-connection` endpoint that tests a (non-persisted) controller configuration and returns a reachability result (`MinerControllerTestConnectionSchema`)
  - `MinerActionService.test_miner_controller_connection()` builds a fresh, uncached adapter from the controller entity and verifies the device responds (status / hashrate / power / device info)
  - `AdapterService.build_miner_controller_adapter()` to instantiate an adapter from a controller entity without using or polluting the adapters cache
  - Frontend: "Test Connection" button in the miner controller form, shown only for the PyASIC adapter type, with inline success/error feedback (#46)
- Configure and order controller features directly in the miner creation form, before the miner is saved (#48):
  - New REST endpoint `GET /miner-controllers/{controller_id}/supported-features` returning the feature types a controller supports, without requiring a persisted miner (`MinerActionService.get_controller_supported_features`).
  - The "Add Miner" form now shows a controller's features as soon as it is selected (with the backend defaults: enabled, priority 50), so priority and enabled/disabled state can be set during creation.
  - On save, the chosen priority/enabled values are applied after the controllers are linked. This also works for controllers newly added to an existing miner, without requiring a second save.
- Fetch device data (max hash rate, max power and model/hostname) from the controller while creating a miner, without saving it first (#49):
  - New REST endpoints `GET /miner-controllers/{controller_id}/limits` and `GET /miner-controllers/{controller_id}/info`, backed by `MinerActionService.get_controller_limits` / `get_controller_info`, which query a controller directly via a temporary miner.
  - The "Add Miner" form now enables the "fetch from miner" buttons for Max Hash Rate, Max Power and Model when at least one controller is selected, trying the selected controllers until one provides the value.
- **Heat Management (Climate domain)** — manage heat as a primary asset, driving mining to keep a space at a target temperature (#44):
  - `ClimateZone` (room/area to heat) and `ClimateMonitor` (temperature sensor) with daily temperature schedule, hysteresis and default target
  - Climate monitor adapters: Home Assistant API and Dummy
  - Climate zones can be attached to an optimization unit; the optimizer collects per-zone readings and exposes the thermal state to the rule engine, so policies can drive mining toward the target temperature
  - Example "Solar Surplus Room Heating" policy
  - Frontend: climate zones/monitors management and a climate dashboard

### Changed

- **Frontend visual redesign**: a flatter, denser dark look for the whole UI. The brand palette (primary green `#beffa3`, secondary amber `#f4b860`, accent red `#fe5f55`), the Plus Jakarta Sans font, the Phosphor icon set and the rounded corners are unchanged.
  - Flat, unified surfaces in the `edge` theme (`frontend/src/style.css`): the page, the sidebar and the outer container of each view share `base-100`, small cards and panels sit on `base-200`, separated by hairline `base-300` borders and no elevation shadows. Denser base type scale (`14.4px`).
  - New shared utilities: `.panel`, `.status-badge` (with `success`/`warning`/`error`/`info`/`neutral` variants), `.eyebrow` and `.section-title`.
  - Hardcoded surfaces (`bg-neutral-800`, translucent `bg-base-100/*` card roots, modal backgrounds) moved onto theme tokens for a consistent look across all pages.
  - Sidebar grouped into `Monitoring` / `Configuration` / `System` sections. On desktop it pushes the content and collapses to an icon-only rail, where clicking a group icon expands the sidebar and opens that group's first page; on mobile it is an overlay drawer with a backdrop that closes on navigation or on a click outside. The menu scrolls when many groups are expanded, and the active item is a solid brand-green fill.
  - The top bar stays visible and shows the current section and page title; the bottom bar status pills use `.status-badge`.
  - New `EdgeToggle` component replacing the DaisyUI toggle.
  - Modals are rendered at the document body, fit the visible viewport on mobile and stack their footer buttons full-width on small screens.
  - Mobile usability: card edit/delete actions are always visible, rule cards and the Start/Stop rules tab switcher adapt to small screens, and the settings KPI stat cards fit on a single row.
  - Smaller refinements: clearer feature groups in the miner modal, single-line ID tooltips with copy feedback, readable axis labels on the Home Loads chart, a `danger` style for the delete confirmation button, and the System settings page aligned with the new shell.
- Reorganized configuration forms for readability: each entity field is now paired with its unit of measure on the same row, and fields are grouped by domain (Power / Energy) when at least two domains are present, preserving the chronological order within each group. Applied generically to all schema-driven configuration forms (#17).
- Paired entity/unit fields now use a compact layout: the unit segmented control is rendered inline next to the entity input, so each row keeps a single label and helper text and stays aligned regardless of text length. Configuration modals were widened for more breathing room (#17).
- Miner controller add/edit form now uses the shared schema-driven configuration form, so Home Assistant controllers (e.g. generic socket) benefit from entity/unit pairing and the unit segmented controls like the other forms (#17, #18).
- Cleaned up sidebar header: removed the "Edge Mining" text label and the username placeholder, left-aligned the logo with the sidebar menu items, and refined the green glow to originate from the logo area (#33).
- `MinerActionService`: extracted shared `_read_miner_info` / `_read_miner_limits`helpers and a `_temp_miner_for_controller` builder, reused by the miner- and controller-level info/limits/details reads.
- System configuration (timezone, latitude, longitude, scheduler interval) now lives in the database and is managed from the app; the values are seeded from defaults on first run (#54).
- Restructured the root `README.md` into an overview-first layout (project description, features, ecosystem, quick start with collapsible commands, documentation index) and moved the detailed installation, configuration and operations content into a new `docs/INSTALL.md`. Added a 256x256 project logo (`images/logo.png` and its `images/logo.svg` source) generated from the frontend mark.
- Errors behind the 5xx responses of the miner endpoints are now logged with their traceback.

### Removed

- Environment variables `TIMEZONE`, `LATITUDE`, `LONGITUDE` and `SCHEDULER_INTERVAL_SECONDS` are no longer read; these settings are now managed from the System settings page. Existing values in `.env` are ignored (#54).

### Fixed

- **Home load history timezone handling**: the optimization loop built its 24h look-back window with a naive `datetime.now()`, clashing with the timezone-aware (UTC) timestamps returned by Home Assistant and the persistence layer and raising "can't compare offset-naive and offset-aware datetimes". The look-back window, the merged-consumption timestamp and the history purge cut-off now use UTC-aware timestamps consistently (`optimization_service.py`, `home_load_history_service.py`).
- Unified the dashboard background color with the rest of the interface: the main content area now uses the same grey (`base-100`) as the sidebar, cards, top bar, and bottom bar instead of a lighter `base-200`, reinforcing the flat visual style (#32).
- **System settings location map**: the map tiles were served by CARTO basemaps, which now require an API key and returned an "API key required" placeholder instead of the map. The location picker now uses the Esri Dark Gray Canvas basemap (with a labels overlay), which needs no key and keeps the dark look (`LocationMapPicker.vue`).

## [Pre-Release Rev3]

### Added

- **Mining Performance Analysis Domain** (`edge_mining/domain/performance/`):
  - Value objects: `MiningReward`, `PoolWorkerStats`, `PoolStats`, `PayoutSchedule` in `value_objects.py` (renamed from misspelled `values_objects.py`)
  - Entity `MiningSession` for tracking aggregated mining activity (`entities.py`)
  - Common types: `PayoutFrequency` enum, `Satoshi` NewType (`common.py`)
  - Domain exceptions: `MiningPoolUnreachableError`, `MiningPoolAuthError`, `MiningPoolResponseError`
  - Domain events: `RewardReceivedEvent`, `HashrateDropDetectedEvent` (`events.py`)
  - Async `MiningPerformanceTrackerPort` contract for live pool data (stats, rewards history, payout schedule, workers)

- **Pool Tracker Adapters** (`edge_mining/adapters/domain/performance/trackers/`):
  - `OceanMiningPerformanceTracker` — public Ocean pool API integration (no authentication, Bitcoin address based)
  - `BraiinsPoolMiningPerformanceTracker` — Braiins Pool v1 API integration using `Pool-Auth-Token` header
  - Corresponding adapter factories (`OceanMiningPerformanceTrackerFactory`, `BraiinsPoolMiningPerformanceTrackerFactory`)
  - Abstract `MiningPerformanceTrackerAdapterFactory` in `shared/interfaces/factories.py`

- **REST API** (`edge_mining/adapters/domain/performance/fast_api/router.py`):
  - 13 endpoints under `/api/v1` covering tracker CRUD, type discovery, config schema inspection, external service listing, connectivity test, live stats, workers, rewards history, payout schedule
  - Error mapping: `MiningPoolAuthError` → 401, `MiningPoolUnreachableError` → 503, `MiningPoolResponseError` → 502, `NotFoundError` → 404, `ConfigurationError` → 400

- **Pydantic Schemas** (`edge_mining/adapters/domain/performance/schemas.py`):
  - Tracker CRUD schemas with `to_model`/`from_model` converters
  - Per-adapter config schemas (Dummy, Ocean requires `bitcoin_address`, Braiins Pool requires `api_token`) + `MINING_PERFORMANCE_TRACKER_CONFIG_SCHEMA_MAP`
  - Response schemas: `HashRateSchema`, `PoolWorkerStatsSchema`, `PoolStatsSchema`, `MiningRewardSchema`, `PayoutScheduleSchema`, `MiningPerformanceSnapshotSchema` (all with both `from_model` and `to_model`)

- **MiningPerformanceSnapshot Value Object** (`edge_mining/domain/performance/value_objects.py`):
  - Consolidated snapshot grouping `current_hashrate` + `pool_stats` + `payout_schedule` under a single `timestamp`, following the same pattern as `EnergyStateSnapshot` and `MinerStateSnapshot`
  - Exposed to the rule engine via the new `DecisionalContext.mining_performance` field — enables rules on aggregated metrics (24h/7d average hashrate, unpaid balance, estimated next payout, payout frequency/threshold)

- **Interactive CLI** (`edge_mining/adapters/domain/performance/cli/commands.py`):
  - New main menu option "Manage Mining Performance Trackers" (list, create, update, delete, test, show stats/workers/rewards/payout)
  - Adapter-aware configuration wizard with dict-dispatch handler map
  - Async-to-sync bridging via `run_async_func` helper

- **Configuration & Wiring**:
  - `MINING_PERFORMANCE_TRACKER_CONFIG_TYPE_MAP` and `MINING_PERFORMANCE_TRACKER_EXTERNAL_SERVICE_MAP` in `shared/adapter_maps/performance.py`
  - New adapter configs (`DummyMiningPerformanceTrackerConfig`, `OceanMiningPerformanceTrackerConfig`, `BraiinsPoolMiningPerformanceTrackerConfig`)
  - Nine new `ConfigurationService` methods for tracker lifecycle management
  - `ConfigurationUpdatedEventType.MINING_PERFORMANCE_TRACKER` event type
  - `adapter_service.py` registers the three tracker factories

- **Shared Helper** (`edge_mining/domain/common.py`):
  - `utc_now_timestamp()` function to produce fresh `Timestamp` values for dataclass `default_factory` usage

- **Rate-limit / caching layer for pool trackers** (`edge_mining/adapters/domain/performance/trackers/_base.py`):
  - New shared base class `CachedRateLimitedTrackerBase` providing per-method TTL caching and exponential backoff (5s / 10s / 20s / 40s / 80s with ±20% jitter) around HTTP 429 responses
  - `MiningPoolRateLimitedError` domain exception (with optional `retry_after` hint) raised when the pool signals throttling; mapped to HTTP 429 by the REST router (including `Retry-After` response header) and displayed with hint in the CLI
  - Stale-while-error fallback: when all retries are exhausted a cached value — even if past its TTL — is served in preference to propagating the error; the error is only re-raised when no cached value exists
  - In-memory cache keyed by `(method_name, args_tuple)` so methods with arguments (e.g. `get_recent_rewards(limit)`) get separate cache slots
  - TTL tables (`TTL_MAP`) tuned per pool: hashrate 60s, pool/worker stats 300s (worker data updates every ~5 min upstream), recent rewards 600s, payout schedule 3600s
  - Applied transparently to both `OceanMiningPerformanceTracker` and `BraiinsPoolMiningPerformanceTracker`; `_get()` detects 429 before any auth/5xx mapping and extracts `Retry-After`

- **Tests** — 107 new unit tests across tracker adapters, configuration service, REST router, and CLI commands
- **Tests** — 15 new unit tests for `CachedRateLimitedTrackerBase` (cache hit/miss, TTL expiry, backoff progression, stale-while-error, retry-after handling, cache invalidation) plus 429-detection tests for the Ocean and Braiins adapters

- **Home Load — Phase 3: DecisionalContext Integration**
  - Extended field resolver (`helpers.py`) with dict key lookup for `home_load.devices.<name>.*` paths and `None` guard for `Optional` intermediate fields
  - Pre-computed window properties on `LoadEnergyConsumption`: `next_1h`, `next_2h`, `next_4h`, `last_1h`, `last_4h`, `last_24h`
  - Example YAML rules: `home_load_start_rules.yaml` (3 rules), `home_load_stop_rules.yaml` (4 rules)
  - Fixed existing rules from `home_load_forecast` → `home_load.total_forecast.next_2h.avg_power`
  - 5 new unit tests for dict resolver

- **Home Load — Phase 4: ML Forecast Providers (Statsmodels + XGBoost)**
  - ML optional dependencies: `scikit-learn>=1.5.0`, `statsmodels>=0.14.0`, `xgboost>=2.0.0` in `[ml]` extras
  - `EnergyLoadForecastProviderAdapter.STATSMODELS` and `.XGBOOST` enum values
  - Config dataclasses: `EnergyLoadForecastProviderStatsmodelsConfig`, `EnergyLoadForecastProviderXGBoostConfig`
  - Feature engineering utilities (`features.py`): `intervals_to_hourly_series()`, `fill_missing_hours()`, `build_calendar_features()`, `build_lag_features()`, `prepare_supervised_dataset()`
  - `LoadConsumptionModel` entity with `model_bytes` (serialized pickle), MAE/RMSE metrics, `is_active` flag
  - `LoadConsumptionModelRepository` port + three implementations: InMemory, SQLite, SQLAlchemy
  - `load_consumption_models` database table with composite index on `(adapter_type, device_id, is_active)`
  - Alembic migration `c3d4e5f6a7b8` for `load_consumption_models` table
  - `StatsmodelsForecastProvider` (Holt-Winters exponential smoothing) with factory, lazy import
  - `XGBoostForecastProvider` (gradient boosting with calendar + lag features) with factory, lazy import
  - `LoadForecastModelTrainingService`: nightly batch training with holdout evaluation + best model promotion
  - Pydantic schemas: `EnergyLoadForecastProviderStatsmodelsConfigSchema`, `EnergyLoadForecastProviderXGBoostConfigSchema`
  - Scheduler cron job at 04:00 for nightly ML model training

- **Home Load — API Completion**
  - `ConfigurationServiceInterface`: 10 new abstract CRUD methods for `EnergyLoadForecastProvider` (5) and `EnergyLoadHistoryProvider` (5)
  - `ConfigurationService`: implemented `add_`, `get_`, `list_`, `update_`, `remove_energy_load_forecast_provider`
  - Completed 5 forecast provider REST endpoints (previously stubs returning 501/empty):
    - `GET /energy-load-forecast-providers` — list all providers
    - `POST /energy-load-forecast-providers` — create and persist provider
    - `GET /energy-load-forecast-providers/{id}` — get provider by ID
    - `PUT /energy-load-forecast-providers/{id}` — update provider with config deserialization
    - `DELETE /energy-load-forecast-providers/{id}` — remove provider

### Changed
- `MiningPerformanceTrackerPort` methods are now `async`; the dummy tracker adapter has been adapted accordingly
- `OptimizationService` now awaits `get_current_hashrate` calls to match the async port contract, and consolidates the three tracker calls behind a new private helper `_build_mining_performance_snapshot` that returns a single `MiningPerformanceSnapshot`
- Replaced `DecisionalContext.tracker_current_hashrate: Optional[HashRate]` with `mining_performance: Optional[MiningPerformanceSnapshot]`; `DecisionalContextSchema` and the rule engine `OPERATOR_EXAMPLES[LTE]` example updated accordingly (new field path: `mining_performance.current_hashrate.value`)
- Interactive CLI main menu: "Run all optimization units" shifted from option 8 to 9 to accommodate the new tracker menu at option 8
- Replaced per-module `_utc_now_timestamp()` helpers in `domain/performance/entities.py` and `domain/performance/value_objects.py` with the shared `utc_now_timestamp()` from `domain/common.py`
- `AdapterService`: new factory branches for STATSMODELS and XGBOOST with `model_repo` injection
- `PersistenceSettings`: added `load_consumption_model_repo` field
- `Services` dataclass: added `load_forecast_training_service` field
- `AutomationScheduler`: accepts optional `load_forecast_training_service`, schedules nightly training
- `bootstrap.py`: `LoadConsumptionModelRepository` wired in all three persistence branches (InMemory/SQLite/SQLAlchemy)

### Fixed
- Replaced latent `default_factory=Timestamp(datetime.now())` bugs (which froze a single timestamp at class-definition time) with the proper callable `utc_now_timestamp`, producing a fresh timestamp per instance
- **Braiins Pool adapter aligned to post-FPPS API schema** (`edge_mining/adapters/domain/performance/trackers/braiins_pool.py`): the adapter was reading pre-FPPS field names that were removed in the November 2023 migration, so `unpaid_balance`, worker `valid_shares`, `payout_schedule.threshold` and `payout_schedule.next_payout_at` were always `None` in the `DecisionalContext`. Mapping now follows the current schema:
  - `unpaid_balance` reads `current_balance` (previously `unconfirmed_reward`, removed upstream)
  - current-hashrate fallback chain uses `hash_rate_60m` (previously `hash_rate_1h`, which never existed)
  - `average_hashrate_7d` is left `None` (Braiins exposes only 24h/yesterday aggregates)
  - `PayoutSchedule` is now `DAILY` with `threshold=None` and `next_payout_at=None` (FPPS pays daily, threshold is no longer configurable)
  - Worker `valid_shares` maps to `shares_24h` (the only cumulative share metric exposed); `stale_shares`/`rejected_shares` stay `None` as Braiins doesn't surface them

## [Pre-Release Rev2]

### Added
- **Miner Aggregate Root** (`edge_mining/domain/miner/aggregate_roots.py`):
  - Promotes `Miner` to a full aggregate root with feature management capabilities
  - Feature CRUD: `add_feature()`, `remove_feature()`, `remove_features_by_controller()`
  - Feature queries: `get_active_feature()`, `get_features_by_controller()`, `get_features_by_type()`, `get_controller_ids()`, `has_feature()`
  - Feature configuration: `enable_feature()`, `disable_feature()`, `set_feature_priority()`

- **Miner Feature System** (`edge_mining/domain/miner/ports.py`):
  - `MinerFeature` value object with identity based on `(feature_type, controller_id)` pair and configurable priority/enabled state
  - `MinerFeatureType` enum with 17 values across 4 categories: monitoring (9), control (4), detection (3)
  - `MinerFeaturePort` abstract base with MRO-based introspection via `get_supported_features()` class method
  - **Monitoring Ports**: `HashrateMonitorPort`, `PowerMonitorPort`, `StatusMonitorPort`, `HashboardMonitorPort`, `InletTemperatureMonitorPort`, `OutletTemperatureMonitorPort`, `InternalFanSpeedMonitorPort`, `ExternalFanSpeedMonitorPort`, `OperationalMonitorPort`
  - **Control Ports**: `MiningControlPort`, `PowerControlPort`, `InternalFanControlPort`, `ExternalFanControlPort`
  - **Detection Ports**: `MaxPowerDetectionPort`, `MaxHashrateDetectionPort`, `DeviceInfoPort`

- **New Value Objects** (`edge_mining/domain/miner/value_objects.py`):
  - Measurement types: `Temperature`, `FanSpeed`, `Voltage`, `Frequency` frozen dataclasses with value and unit
  - `MinerInfo`: Device information with model, serial number, firmware type (Stock, BOS+, VNish, etc.), firmware version, MAC address, hostname, hashboard/chip/fan count
  - `MinerLimit`: Miner limits with optional `max_power` (Watts) and `max_hash_rate` (HashRate)
  - `HashboardSnapshot`: Per-board metrics (chip/board temperature, voltage, frequency, hash rate, nominal hash rate, hash rate error)
  - Extended `MinerStateSnapshot` with: `inlet_temperature`, `outlet_temperature`, `internal_fan_speed` (list), `hashboards` (list), and convenience properties (`max_chip_temperature`, `avg_board_temperature`, etc.)

- **New Pydantic Schemas** (`edge_mining/adapters/domain/miner/schemas.py`):
  - `TemperatureSchema`, `FanSpeedSchema`, `VoltageSchema`, `FrequencySchema` with unit validation
  - `HashboardSnapshotSchema`, `MinerInfoSchema`, `MinerFeatureSchema`, `FeaturePrioritySchema`
  - `MinerLimitSchema` with validation, `from_model()`/`to_model()` conversion for `MinerLimit` value object

- **`miner_features` Database Table** (`edge_mining/adapters/domain/miner/tables.py`):
  - Columns: `id`, `miner_id` (FK), `controller_id` (FK), `feature_type`, `priority` (default 50), `enabled` (default True)
  - Helper functions: `load_features_for_miner()`, `save_features_for_miner()`

- **New API Endpoints** (`edge_mining/adapters/domain/miner/fast_api/router.py`):
  - `GET /miners/{miner_id}/info` — Get miner device information (model, serial number, firmware version, etc.)
  - `GET /miners/{miner_id}/limits` — Get miner limits (max power, max hash rate) via `MaxPowerDetectionPort` and `MaxHashrateDetectionPort`
  - `GET /miners/{miner_id}/features` — List miner features
  - `POST /miners/{miner_id}/features/{controller_id}/{feature_type}/enable` — Enable a feature
  - `POST /miners/{miner_id}/features/{controller_id}/{feature_type}/disable` — Disable a feature
  - `PUT /miners/{miner_id}/features/{controller_id}/{feature_type}/priority` — Set feature priority
  - `POST /miners/{miner_id}/link-controller/{controller_id}` — Link controller and auto-create features
  - `POST /miners/{miner_id}/unlink-controller` — Remove all features from a controller

### Changed
- **Full Async Refactoring**:
  - All `MinerActionServiceInterface` methods are now `async`: `start_miner()`, `stop_miner()`, `get_miner_status()`, `get_miner_consumption()`, `get_miner_hashrate()`, `get_miner_info()`, `sync_all_miners()`
  - All `ConfigurationServiceInterface` miner management methods are now `async`: `add_miner()`, `update_miner()`, `remove_miner()`, `activate_miner()`, `deactivate_miner()`, `add_miner_controller()`, `update_miner_controller()`, `remove_miner_controller()`
  - Miner controller adapters, energy providers, forecast providers, and external services refactored to support asynchronous operations
  - Miner feature port methods updated to `async`
  - `OptimizationService` methods `get_decisional_context()` and `test_rules()` are now `async`

- **`AdapterService`** (`edge_mining/application/services/adapter_service.py`):
  - New methods: `get_miner_controller_adapter()`, `get_miner_feature_port()` for dynamic port-based adapter resolution
  - `sync_miner_features()` method for reconciling stored vs. actual controller features
  - Async initialization of external services with instance caching

- **`ConfigurationService`** (`edge_mining/application/services/configuration_service.py`):
  - New methods: `set_miner_controller()`, `unlink_controller_from_miner()`, `unlink_miner_controller()`, `enable_miner_feature()`, `disable_miner_feature()`, `set_miner_feature_priority()`

- **`MinerActionService`** (`edge_mining/application/services/miner_action_service.py`):
  - Uses `AdapterService` to dynamically resolve feature ports instead of direct controller access
  - New `get_miner_info()` method using `DeviceInfoPort`
  - New `get_miner_limits()` method using `MaxPowerDetectionPort` and `MaxHashrateDetectionPort`

- **CLI Commands** (`edge_mining/adapters/domain/miner/cli/commands.py`):
  - Refactored miner controller handling to support linking after creation
  - New `unlink_controller_from_miner()` command
  - Uses `run_async_func()` for async service calls

- **Dependencies**: Updated `pyasic` to version `0.78.10`

### Fixed
- Fixed data integrity validation and cleanup for unknown miner features in database

## [Pre-Release Rev1]

### Added
- **Event-Driven Architecture**:
  - `InMemoryEventBus` (`edge_mining/adapters/infrastructure/event_bus/in_memory_event_bus.py`): Dual delivery mode event bus supporting blocking and fire-and-forget handlers via `asyncio.create_task()`
  - `ConfigurationUpdatedEvent` (`edge_mining/application/events/configuration_events.py`): Application-level event for cache invalidation with `ConfigurationUpdatedEventType` and `ConfigurationAction` enums
  - `MinerStateChangedEvent` (`edge_mining/domain/miner/events.py`): Emitted on miner start/stop with old and new status
  - `EnergyStateSnapshotUpdatedEvent` (`edge_mining/domain/energy/events.py`): Emitted when energy state is read
  - `RuleEngagedEvent` (`edge_mining/domain/optimization_unit/events.py`): Emitted when a policy rule produces a mining decision
  - `DecisionalContextUpdatedEvent` (`edge_mining/domain/policy/events.py`): Emitted when decisional context is composed

- **WebSocket Infrastructure**:
  - `WebSocketManager` (`edge_mining/adapters/infrastructure/websocket/manager.py`): Real-time event broadcasting to connected clients with wildcard topic subscriptions (e.g. `energy.*`, `miner.state`)
  - `WebSocketEventHandler` base class and 5 domain handlers: `MinerWebSocketHandler`, `EnergyWebSocketHandler`, `PolicyWebSocketHandler`, `OptimizationUnitWebSocketHandler`, `ConfigurationWebSocketHandler`
  - Available topics: `config.updated`, `energy.state`, `miner.state`, `policy.context`, `rule.engaged`
  - `WebSocketMessage` NamedTuple and `WebSocketEventRegistration` dataclass for type-safe event routing

- **Testing**:
  - Unit tests for all 5 domain events (`tests/unit/application/events/`)
  - Unit tests for `DomainEvent` base class (`tests/unit/domain/test_events.py`)
  - Unit tests for `WebSocketManager` (`tests/unit/adapters/infrastructure/websocket/test_websocket_manager.py`): lifecycle, subscriptions, wildcard matching, broadcast
  - Unit tests for `InMemoryEventBus` (`tests/unit/adapters/infrastructure/test_in_memory_event_bus.py`)
  - Integration tests for configuration event flow (`tests/unit/application/services/test_configuration_event_flow.py`)

- **Documentation**:
  - `docs/architecture/event_bus.md` — Event Bus architecture design
  - `docs/WEBSOCKET.md` — WebSocket client guide and architecture

- **`MinerStateSnapshot` Value Object** (`edge_mining/domain/miner/value_objects.py`):
  - New frozen dataclass representing the runtime operational state of a miner
  - Fields: `status` (MinerStatus), `hash_rate` (Optional[HashRate]), `power_consumption` (Optional[Watts])
  - Follows the Single Responsibility Principle: separates real-time state from static configuration

- **`MinerStateSnapshotSchema`** (`edge_mining/adapters/domain/miner/schemas.py`):
  - Pydantic schema for serialization/deserialization of `MinerStateSnapshot`
  - Methods: `from_model()`, `to_model()` for domain ↔ schema conversion

### Changed
- **`Miner` Entity** (`edge_mining/domain/miner/entities.py`):
  - **BREAKING**: Removed runtime state fields: `status`, `hash_rate`, `power_consumption`
  - **BREAKING**: Removed methods: `turn_on()`, `turn_off()`, `update_status()`
  - Simplified `deactivate()` to only set `self.active = False`
  - Entity now represents only static configuration: `name`, `model`, `hash_rate_max`, `power_consumption_max`, `active`, `controller_id`

- **`DecisionalContext`** (`edge_mining/domain/policy/value_objects.py`):
  - Added `miner_state: Optional[MinerStateSnapshot]` field for runtime state access
  - Existing `miner: Optional[Miner]` field retained for static configuration access

- **`OptimizationPolicy`** (`edge_mining/domain/policy/aggregate_roots.py`):
  - Updated `decide_next_action()` to read status from `decisional_context.miner_state.status` instead of `decisional_context.miner.status`

- **Repositories** (`edge_mining/adapters/domain/miner/repositories.py`):
  - `SqliteMinerRepository`: Removed `status`, `hash_rate`, `power_consumption` from schema, SQL queries, and row mapping
  - `SqlAlchemyMinerRepository`: Removed runtime state fields from `update()` method

- **SQLAlchemy Tables** (`edge_mining/adapters/domain/miner/tables.py`):
  - Removed `MinerStatusType` custom type class
  - Removed `status`, `hash_rate`, `power_consumption` columns from `miners_table`
  - Simplified event listeners to only handle `hash_rate_max` and `power_consumption_max`

- **Pydantic Schemas**:
  - `MinerSchema` (`edge_mining/adapters/domain/miner/schemas.py`): Removed `status`, `hash_rate`, `power_consumption` fields
  - `MinerCreateSchema`: Removed state fields from creation payload
  - `DecisionalContextSchema` (`edge_mining/adapters/domain/policy/schemas.py`): Added `miner_state` field with `MinerStateSnapshotSchema`

- **API Router** (`edge_mining/adapters/domain/miner/fast_api/router.py`):
  - `GET /miners/{miner_id}/status`: Now returns `MinerStateSnapshotSchema` instead of `MinerSchema`
  - `GET /miner-controllers/{controller_id}/miner-details`: Now returns `MinerStateSnapshotSchema`

- **`AdapterService`** (`edge_mining/application/services/adapter_service.py`):
  - Event subscription for `ConfigurationUpdatedEvent` to invalidate service caches

- **`ConfigurationService`** (`edge_mining/application/services/configuration_service.py`):
  - Publishes `ConfigurationUpdatedEvent` on all configuration changes

- **`MinerActionService`** (`edge_mining/application/services/miner_action_service.py`):
  - `start_miner()`/`stop_miner()` now publish `MinerStateChangedEvent` via event bus

- **`bootstrap.py`**: Instantiates `InMemoryEventBus` and injects it into all services; adds `init_websocket_dependencies()` call at startup; runs `sync_all_miners()` on application start

- **CLI Commands** (`edge_mining/adapters/domain/miner/cli/commands.py`):
  - Removed status display from `list_miners()` and `print_miner_details()`

- **Application Interfaces** (`edge_mining/application/interfaces.py`):
  - New `get_miner_limits()` abstract method in `MinerActionServiceInterface`
  - `get_miner_status()`: Return type changed from `Optional[MinerStatus]` to `Optional[MinerStateSnapshot]`
  - `get_miner_details_from_controller()`: Return type changed from `Optional[Miner]` to `Optional[MinerStateSnapshot]`
  - `add_miner()`: Removed `status` parameter

- **Application Services**:
  - `MinerActionService` (`edge_mining/application/services/miner_action_service.py`): Refactored all methods to build and return `MinerStateSnapshot` instead of mutating/persisting the `Miner` entity state
  - `ConfigurationService` (`edge_mining/application/services/configuration_service.py`): Removed `status` from `add_miner()`
  - `OptimizationService` (`edge_mining/application/services/optimization_service.py`): Updated context building to create `MinerStateSnapshot` objects; removed `miner.turn_on()`/`miner.turn_off()` calls and state persistence after decisions

- **Rule Engine** (`edge_mining/adapters/infrastructure/rule_engine/schemas.py`):
  - Updated operator examples from `miner.status` to `miner_state.status`

- **YAML Rule Files** (`data/examples/rules/stop/`):
  - Updated `advanced_stop_rules.yaml` and `basic_stop_rules.yaml`: Changed field references from `miner.status` to `miner_state.status`

- **Alembic Migration** (`alembic/versions/4e55fe6113c7_initial_schema_with_all_tables.py`):
  - Removed columns `status`, `hash_rate`, `power_consumption` from `miners` table definition
  - Removed `MinerStatusType()` reference (custom type no longer exists)

- **WebSocket event handlers**: Refactored to use topic strings and return `WebSocketMessage` payloads; `broadcast_message()` updated to use `WebSocketMessage` type

- **`FORECAST_PROVIDER`** added to `ConfigurationUpdatedEventType` enum

### Fixed
- Fixed unterminated string literal in `MinerActionServiceInterface` docstring
- Fixed connection error handling for Home Assistant API with client reset and improved logging
- Fixed external service update logic to handle missing configuration classes
- Fixed database directory creation for SQLite connections when using SQLAlchemy persistence adapter
- Fixed critical error handling replaced with warnings for missing energy values in Home Assistant monitors
- Fixed missing import for sqlalchemy in migration script

## [Pre-Release]

### Added
- **Automatic Alembic Migrations**: Database migrations now run automatically on application startup
  - New module `edge_mining/adapters/infrastructure/persistence/sqlalchemy/migrations.py`
  - CLI tool `scripts/migrate.py` for manual migration management
  - Configuration option `RUN_MIGRATIONS_ON_STARTUP` in settings (default: true)
  - Commands: `status`, `upgrade`, `downgrade`, `create`, `history`
  - Method `initialize_database()` in `BaseSQLAlchemyRepository` that handles complete DB initialization

- **Documentation**:
  - `docs/ALEMBIC_MIGRATIONS.md` - Complete guide to migration system
  - `docs/MIGRATION_EXAMPLE.md` - Practical example of adding a field

- **Testing Infrastructure**:
  - **Unit Tests** (42 tests):
    - `tests/unit/adapters/domain/energy/test_tables_event_listeners.py` - Complete test suite for SQLAlchemy event listeners
    - Tests for `load` event listeners (EntityId, enum, and value object conversions from database)
    - Tests for `before_insert/update` event listeners (flattening composites before persistence)
    - Tests for `after_insert/update` event listeners (restoring composites after persistence)
    - Tests for configuration deserialization and value object round-trip conversion
  - **Integration Tests** (34 tests):
    - `tests/integration/adapters/persistence/test_sqlalchemy_energy_repositories.py` (21 tests) - Full CRUD operations with real database
    - `tests/integration/adapters/persistence/test_alembic_migrations.py` (9 tests) - Alembic migration system validation
    - `tests/integration/adapters/persistence/test_e2e_persistence.py` (8 tests) - End-to-end persistence workflows

### Changed
- **`BaseSQLAlchemyRepository`**:
  - Added `initialize_database()` method that encapsulates all database setup logic
  - Added `run_migrations` parameter to constructor
  - Improved separation of concerns by moving migration logic from bootstrap to repository
  - **BREAKING**: Removed `create_all_tables()` method - all schema changes must now go through Alembic migrations
  - Fail-fast approach: initialization fails clearly if migrations fail (no silent fallback)
- **SQLAlchemy Event Listeners** (`edge_mining/adapters/domain/energy/tables.py`):
  - Enhanced 4-phase conversion system for domain entities ↔ database mapping
  - `load` listeners: Convert database strings to EntityId, enums, and value objects
  - `before_insert/update` listeners: Flatten value objects to primitives before persistence
  - `after_insert/update` listeners: Restore EntityId, enums, and value objects after persistence
  - Added type ignore comments with explanatory notes for runtime type conversions
  - Fixed foreign key conversions (energy_monitor_id, forecast_provider_id, external_service_id)
- **`bootstrap.py`**: Simplified database initialization using `initialize_database()`
- **`alembic/env.py`**: Updated to use shared metadata registry from SQLAlchemy imperative mapping
- **`.env.example`**: Added migration configuration examples and multi-database support
- **`README.md`**: Added database migrations section with usage instructions
- **Settings**: Added `run_migrations_on_startup` configuration option

### Fixed
- Migration path calculation now correctly resolves project root
- Better error handling for migration failures with graceful fallback
- Improved encapsulation: database initialization logic moved to appropriate layer
- Fixed import error in `tests/unit/adapters/infrastructure/rule_engine/test_rule_evaluator.py` (OperatorType import path)
- SQLAlchemy event listeners now correctly handle all type conversions between domain and database layers
- EntityId conversions for primary keys and foreign keys (energy_monitor_id, forecast_provider_id, external_service_id)
- Enum conversions (EnergySourceType, EnergyMonitorAdapter) in both directions
- Value object conversions (Watts, Battery, Grid) with proper serialization/deserialization
