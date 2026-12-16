"""Action service for miners, energy, and optimizations."""

from typing import List, Optional, Set

from edge_mining.application.interfaces import (
    AdapterServiceInterface,
    EventBusInterface,
    MinerActionHookServiceInterface,
    MinerActionServiceInterface,
)
from edge_mining.application.services.miner_status_reader import read_miner_status
from edge_mining.domain.common import EntityId, Watts
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import (
    MinerAction,
    MinerActionStep,
    MinerFeatureType,
    MinerStatus,
    MiningStatus,
    PowerStatus,
    derive_miner_status,
)
from edge_mining.domain.miner.entities import MinerController
from edge_mining.domain.miner.events import MinerActionCompletedEvent, MinerStateChangedEvent
from edge_mining.domain.miner.exceptions import (
    MinerBusyError,
    MinerControllerConfigurationError,
    MinerNotActiveError,
    MinerNotFoundError,
)
from edge_mining.domain.miner.ports import (
    DeviceInfoPort,
    HashboardMonitorPort,
    HashrateMonitorPort,
    InternalFanSpeedMonitorPort,
    MaxHashrateDetectionPort,
    MaxPowerDetectionPort,
    MinerRepository,
    MiningControlPort,
    OperationalMonitorPort,
    PowerControlPort,
    PowerMonitorPort,
    MiningStatusMonitorPort,
    PowerStatusMonitorPort,
)
from edge_mining.domain.miner.services import plan_miner_action
from edge_mining.domain.miner.value_objects import (
    ActionOrigin,
    HashRate,
    MinerActionRequest,
    MinerActionResult,
    MinerFeature,
    MinerInfo,
    MinerLimit,
    MinerStateSnapshot,
)
from edge_mining.shared.logging.port import LoggerPort


class MinerActionService(MinerActionServiceInterface):
    """Handles actions on miners"""

    def __init__(
        self,
        adapter_service: AdapterServiceInterface,
        miner_repo: MinerRepository,
        event_bus: Optional[EventBusInterface] = None,
        logger: Optional[LoggerPort] = None,
        hook_service: Optional[MinerActionHookServiceInterface] = None,
    ):
        # Services
        self.adapter_service = adapter_service
        self.hook_service = hook_service

        # Domains
        self.miner_repo = miner_repo

        # Infrastructure
        self._event_bus = event_bus
        self.logger = logger

        # Miners with an action in progress: one action at a time per miner
        self._busy_miners: Set[EntityId] = set()

    @staticmethod
    def _temp_miner_for_controller(controller_id: EntityId) -> Miner:
        """Build a throwaway miner exposing every feature for a single controller.

        Used to query a controller directly (info, limits, details) before a real
        miner has been persisted, so the adapter service can resolve its ports.
        """
        temp_features = [MinerFeature(feature_type=ft, controller_id=controller_id) for ft in MinerFeatureType]
        return Miner(
            name="Unknown",
            model="Unknown",
            hash_rate_max=None,
            power_consumption_max=None,
            active=True,
            features=temp_features,
        )

    async def _read_miner_info(self, miner: Miner) -> Optional[MinerInfo]:
        """Read device information for a miner via its DeviceInfoPort."""
        port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.DEVICE_INFO_DETECTION)
        if not port or not isinstance(port, DeviceInfoPort):
            raise MinerControllerConfigurationError(f"No device info port available for miner {miner.name}.")

        return await port.get_device_info()

    async def _read_miner_limits(self, miner: Miner) -> Optional[MinerLimit]:
        """Read max power / max hash rate for a miner via its detection ports."""
        # --- Retrieve max power limit ---
        max_power = None
        power_port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.MAX_POWER_DETECTION)
        if power_port and isinstance(power_port, MaxPowerDetectionPort):
            max_power = await power_port.get_max_power()
        else:
            if self.logger:
                self.logger.warning(f"No max power detection port available for miner {miner.name}. Returning None.")

        # --- Retrieve max hash rate limit ---
        max_hash_rate = None
        hashrate_port = await self.adapter_service.get_miner_feature_port(
            miner, MinerFeatureType.MAX_HASHRATE_DETECTION
        )
        if hashrate_port and isinstance(hashrate_port, MaxHashrateDetectionPort):
            max_hash_rate = await hashrate_port.get_max_hashrate()
        else:
            if self.logger:
                self.logger.warning(f"No max hashrate detection port available for miner {miner.name}. Returning None.")

        return MinerLimit(max_power=max_power, max_hash_rate=max_hash_rate) if max_power or max_hash_rate else None

    async def get_miner_info(self, miner_id: EntityId) -> Optional[MinerInfo]:
        """Gets the information of the specified miner."""
        if self.logger:
            self.logger.info(f"Getting info for miner {miner_id}")

        miner: Optional[Miner] = self.miner_repo.get_by_id(miner_id)

        if not miner:
            raise MinerNotFoundError(f"Miner with ID {miner_id} not found.")

        return await self._read_miner_info(miner)

    async def get_miner_limits(self, miner_id: EntityId) -> Optional[MinerLimit]:
        """Gets the limits of the specified miner."""
        if self.logger:
            self.logger.info(f"Getting limits for miner {miner_id}")

        miner: Optional[Miner] = self.miner_repo.get_by_id(miner_id)

        if not miner:
            raise MinerNotFoundError(f"Miner with ID {miner_id} not found.")

        return await self._read_miner_limits(miner)

    async def get_controller_info(self, controller_id: EntityId) -> Optional[MinerInfo]:
        """Gets device information directly from a controller, without a persisted miner."""
        if self.logger:
            self.logger.info(f"Getting info from controller {controller_id}")

        return await self._read_miner_info(self._temp_miner_for_controller(controller_id))

    async def get_controller_limits(self, controller_id: EntityId) -> Optional[MinerLimit]:
        """Gets max power / max hash rate directly from a controller, without a persisted miner."""
        if self.logger:
            self.logger.info(f"Getting limits from controller {controller_id}")

        return await self._read_miner_limits(self._temp_miner_for_controller(controller_id))

    # --- Miner Actions ---

    async def execute(self, request: MinerActionRequest) -> MinerActionResult:
        """Execute an action on a miner: the single entry point for every miner action.

        Checks the miner, guards it against concurrent actions, reads its status,
        plans the steps, sends them to the controllers until one succeeds, reads
        the resulting status and publishes the outcome.

        Raises:
            MinerNotFoundError: the miner does not exist.
            MinerNotActiveError: the miner is not active.
            MinerBusyError: another action is in progress on the miner.
            MinerControllerConfigurationError: the miner lacks the controls the action needs.
        """
        action = request.action
        if self.logger:
            self.logger.info(f"Miner {request.miner_id}: {action.value} requested ({request.origin.type.value}).")

        miner = self._get_active_miner(request.miner_id)

        if miner.id in self._busy_miners:
            raise MinerBusyError(f"Another action is in progress on miner {miner.name}.")
        self._busy_miners.add(miner.id)
        try:
            return await self._execute_on(miner, request)
        finally:
            self._busy_miners.discard(miner.id)

    async def _execute_on(self, miner: Miner, request: MinerActionRequest) -> MinerActionResult:
        mining_port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.MINING_CONTROL)
        power_port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.POWER_CONTROL)
        mining_control = mining_port if isinstance(mining_port, MiningControlPort) else None
        power_control = power_port if isinstance(power_port, PowerControlPort) else None

        before = await read_miner_status(self.adapter_service, miner, self.logger)
        plan = plan_miner_action(
            request.action,
            has_mining_control=mining_control is not None,
            has_power_control=power_control is not None,
            power=before.power,
            status=before.status,
        )

        if plan.is_noop:
            if self.logger:
                self.logger.info(f"Miner {miner.name}: {request.action.value} skipped, {plan.skipped_reason}.")
            result = MinerActionResult(
                miner_id=miner.id,
                action=request.action,
                origin=request.origin,
                success=True,
                skipped_reason=plan.skipped_reason,
                old_status=before.status,
                new_status=before.status,
            )
            await self._publish(miner, result)
            return result

        if self.hook_service:
            # A new action cancels what the previous one left to do on this miner
            self.hook_service.cancel_pending(miner.id)
            abort_reason = await self.hook_service.run_before(miner, request.action, request.origin)
            if abort_reason:
                if self.logger:
                    self.logger.warning(f"Miner {miner.name}: {request.action.value} {abort_reason}.")
                result = MinerActionResult(
                    miner_id=miner.id,
                    action=request.action,
                    origin=request.origin,
                    success=False,
                    error=f"Action {abort_reason}",
                    old_status=before.status,
                    new_status=before.status,
                )
                await self._publish(miner, result)
                return result

        sent: List[MinerActionStep] = []
        success = False
        error: Optional[str] = None
        for step in plan.steps:
            sent.append(step)
            try:
                success = await self._run_step(step, mining_control, power_control)
                error = None if success else f"{step.value} reported failure"
            except Exception as e:  # pylint: disable=broad-exception-caught
                success, error = False, f"{step.value} failed: {e}"
            if success:
                break
            if self.logger:
                self.logger.warning(f"Miner {miner.name}: {error}.")

        after = await read_miner_status(self.adapter_service, miner, self.logger)
        result = MinerActionResult(
            miner_id=miner.id,
            action=request.action,
            origin=request.origin,
            success=success,
            steps=tuple(sent),
            error=error,
            old_status=before.status,
            new_status=after.status,
        )

        if self.logger:
            if success:
                self.logger.info(f"Miner {miner.name}: {request.action.value} done ({after.status.value}).")
            else:
                self.logger.error(f"Miner {miner.name}: {request.action.value} failed. {error}")

        await self._publish(miner, result)
        return result

    @staticmethod
    async def _run_step(
        step: MinerActionStep,
        mining_control: Optional[MiningControlPort],
        power_control: Optional[PowerControlPort],
    ) -> bool:
        """Send one step to the controller providing it."""
        if step == MinerActionStep.START_MINING and mining_control:
            return await mining_control.start_mining()
        if step == MinerActionStep.STOP_MINING and mining_control:
            return await mining_control.stop_mining()
        if step == MinerActionStep.POWER_ON and power_control:
            return await power_control.power_on()
        if step == MinerActionStep.POWER_OFF and power_control:
            return await power_control.power_off()
        raise MinerControllerConfigurationError(f"No controller available for {step.value}.")

    async def _publish(self, miner: Miner, result: MinerActionResult) -> None:
        """Publish the outcome of an action and, when the miner changed state, its new state."""
        if not self._event_bus:
            return

        await self._event_bus.publish(
            MinerActionCompletedEvent(
                miner_id=miner.id,
                miner_name=miner.name,
                action=result.action,
                origin=result.origin,
                success=result.success,
                steps=result.steps,
                skipped_reason=result.skipped_reason,
                error=result.error,
                old_status=result.old_status,
                new_status=result.new_status,
            )
        )

        if result.success and not result.skipped:
            await self._event_bus.publish(
                MinerStateChangedEvent(
                    miner_id=miner.id,
                    miner_name=miner.name,
                    old_status=result.old_status,
                    new_status=result.new_status,
                )
            )

    def _get_active_miner(self, miner_id: EntityId) -> Miner:
        """The miner to act on: it must exist and be active."""
        miner: Optional[Miner] = self.miner_repo.get_by_id(miner_id)

        if not miner:
            raise MinerNotFoundError(f"Miner with ID {miner_id} not found.")

        if not miner.active:
            raise MinerNotActiveError(f"Miner {miner_id} is not active.")

        return miner

    async def _execute_manual(self, miner_id: EntityId, action: MinerAction) -> bool:
        result = await self.execute(MinerActionRequest(miner_id=miner_id, action=action, origin=ActionOrigin.manual()))
        return result.success

    async def start_miner(self, miner_id: EntityId) -> bool:
        """Starts the specified miner.

        Powers it on when it is off and power control is available, otherwise
        resumes mining through the firmware.
        """
        return await self._execute_manual(miner_id, MinerAction.START)

    async def stop_miner(self, miner_id: EntityId) -> bool:
        """Stops the specified miner.

        Pauses mining through the firmware when possible, leaving the miner
        powered, otherwise powers it off.
        """
        return await self._execute_manual(miner_id, MinerAction.STOP)

    async def pause_mining(self, miner_id: EntityId) -> bool:
        """Pauses mining through the miner firmware, leaving the miner powered."""
        return await self._execute_manual(miner_id, MinerAction.PAUSE)

    async def resume_mining(self, miner_id: EntityId) -> bool:
        """Resumes mining through the miner firmware."""
        return await self._execute_manual(miner_id, MinerAction.RESUME)

    async def power_on_miner(self, miner_id: EntityId) -> bool:
        """Powers the miner on, for example through a smart plug."""
        return await self._execute_manual(miner_id, MinerAction.POWER_ON)

    async def power_off_miner(self, miner_id: EntityId) -> bool:
        """Powers the miner off, for example through a smart plug."""
        return await self._execute_manual(miner_id, MinerAction.POWER_OFF)

    async def get_miner_consumption(self, miner_id: EntityId) -> Optional[Watts]:
        """Gets the current power consumption of the specified miner."""
        if self.logger:
            self.logger.info(f"Getting power consumption for miner {miner_id}")

        miner: Optional[Miner] = self.miner_repo.get_by_id(miner_id)

        if not miner:
            raise MinerNotFoundError(f"Miner with ID {miner_id} not found.")

        port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.POWER_MONITORING)
        if not port or not isinstance(port, PowerMonitorPort):
            raise MinerControllerConfigurationError(f"No power monitor available for miner {miner_id}.")

        return await port.get_power()

    async def get_miner_hashrate(self, miner_id: EntityId) -> Optional[HashRate]:
        """Gets the current hash rate of the specified miner."""
        if self.logger:
            self.logger.info(f"Getting hash rate for miner {miner_id}")

        miner: Optional[Miner] = self.miner_repo.get_by_id(miner_id)

        if not miner:
            raise MinerNotFoundError(f"Miner with ID {miner_id} not found.")

        port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.HASHRATE_MONITORING)
        if not port or not isinstance(port, HashrateMonitorPort):
            raise MinerControllerConfigurationError(f"No hashrate monitor available for miner {miner_id}.")

        return await port.get_hashrate()

    async def get_miner_status(self, miner_id: EntityId) -> MinerStateSnapshot:
        """Gets the current status of the specified miner as a state snapshot."""
        if self.logger:
            self.logger.info(f"Getting status for miner {miner_id}")

        miner: Optional[Miner] = self.miner_repo.get_by_id(miner_id)

        if not miner:
            raise MinerNotFoundError(f"Miner with ID {miner_id} not found.")

        # Query individual feature ports
        reading = await read_miner_status(self.adapter_service, miner, self.logger)

        hashrate_port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.HASHRATE_MONITORING)
        current_hashrate = None
        if hashrate_port and isinstance(hashrate_port, HashrateMonitorPort):
            current_hashrate = await hashrate_port.get_hashrate()

        power_port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.POWER_MONITORING)
        current_power = None
        if power_port and isinstance(power_port, PowerMonitorPort):
            current_power = await power_port.get_power()

        hashboard_port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.HASHBOARD_MONITORING)
        current_hashboards = []
        if hashboard_port and isinstance(hashboard_port, HashboardMonitorPort):
            current_hashboards = await hashboard_port.get_hashboards()

        internal_fan_port = await self.adapter_service.get_miner_feature_port(
            miner, MinerFeatureType.FAN_SPEED_INTERNAL_MONITORING
        )
        internal_fan_speed = []
        if internal_fan_port and isinstance(internal_fan_port, InternalFanSpeedMonitorPort):
            internal_fan_speed = await internal_fan_port.get_internal_fan_speed()

        operational_port = await self.adapter_service.get_miner_feature_port(
            miner, MinerFeatureType.OPERATIONAL_MONITORING
        )
        blocks_found = None
        system_uptime = None
        if operational_port and isinstance(operational_port, OperationalMonitorPort):
            blocks_found = await operational_port.get_blocks_found()
            system_uptime = await operational_port.get_system_uptime()

        return MinerStateSnapshot(
            status=reading.status,
            power_status=reading.power_status,
            mining_status=reading.mining_status,
            hash_rate=current_hashrate,
            power_consumption=current_power,
            hashboards=current_hashboards,
            internal_fan_speed=internal_fan_speed,
            blocks_found=blocks_found,
            system_uptime=system_uptime,
        )

    async def sync_all_miners(self, include_inactive: bool = False) -> None:
        """Synchronizes the status of all miners from their controllers.

        This method retrieves all miners from the repository and queries their
        respective controllers. Miners without a configured controller or with
        errors are logged but do not block the synchronization of other miners.

        Static configuration (model) is updated if detected from the controller.
        Runtime state (status, hashrate, power) is not persisted — it is
        captured in MinerStateSnapshot as needed by consumers.
        """
        if self.logger:
            self.logger.info("Starting synchronization of all miners status...")

        miners: List[Miner] = self.miner_repo.get_all()
        if not include_inactive:
            miners = [miner for miner in miners if miner.active]

        if not miners:
            if self.logger:
                self.logger.warning("No miners found in the repository.")
            return

        synced_count = 0
        error_count = 0

        for miner in miners:
            try:
                if self.logger:
                    self.logger.debug(f"Syncing status for miner {miner.id} ({miner.name})...")

                reading = await read_miner_status(self.adapter_service, miner, self.logger)
                if not reading.available:
                    if self.logger:
                        self.logger.warning(f"No status monitor for miner {miner.id} ({miner.name}). Skipping.")
                    error_count += 1
                    continue

                current_status = reading.status

                hashrate_port = await self.adapter_service.get_miner_feature_port(
                    miner, MinerFeatureType.HASHRATE_MONITORING
                )
                current_hashrate = None
                if hashrate_port and isinstance(hashrate_port, HashrateMonitorPort):
                    current_hashrate = await hashrate_port.get_hashrate()

                power_port = await self.adapter_service.get_miner_feature_port(miner, MinerFeatureType.POWER_MONITORING)
                current_power = None
                if power_port and isinstance(power_port, PowerMonitorPort):
                    current_power = await power_port.get_power()

                synced_count += 1

                if self.logger:
                    self.logger.debug(
                        f"Miner {miner.id} ({miner.name}) synced: status={current_status.name}, "
                        f"power={current_power}W, hashrate={current_hashrate}"
                    )

            except MinerControllerConfigurationError as e:
                if self.logger:
                    self.logger.warning(f"Configuration error for miner {miner.id} ({miner.name}): {e}")
                error_count += 1
            except Exception as e:
                if self.logger:
                    self.logger.error(f"Error syncing miner {miner.id} ({miner.name}): {e}")
                error_count += 1

        if self.logger:
            self.logger.info(f"Miners status synchronization completed: {synced_count} synced, {error_count} errors.")

    async def get_miner_details_from_controller(self, controller_id: EntityId) -> MinerStateSnapshot:
        """Get details of a miner from its controller as a state snapshot."""
        if self.logger:
            self.logger.info(f"Getting miner details from controller {controller_id}")

        # Create a temporary miner with features for all possible feature types
        # so the adapter service can resolve the controller
        temp_miner = self._temp_miner_for_controller(controller_id)

        # Query via feature ports
        reading = await read_miner_status(self.adapter_service, temp_miner, self.logger)
        current_status = reading.status

        operational_port = await self.adapter_service.get_miner_feature_port(
            temp_miner, MinerFeatureType.OPERATIONAL_MONITORING
        )
        blocks_found = None
        system_uptime = None
        if operational_port and isinstance(operational_port, OperationalMonitorPort):
            blocks_found = await operational_port.get_blocks_found()
            system_uptime = await operational_port.get_system_uptime()

        hashrate_port = await self.adapter_service.get_miner_feature_port(
            temp_miner, MinerFeatureType.HASHRATE_MONITORING
        )
        current_hashrate = None
        if hashrate_port and isinstance(hashrate_port, HashrateMonitorPort):
            current_hashrate = await hashrate_port.get_hashrate()

        power_port = await self.adapter_service.get_miner_feature_port(temp_miner, MinerFeatureType.POWER_MONITORING)
        current_power = None
        if power_port and isinstance(power_port, PowerMonitorPort):
            current_power = await power_port.get_power()

        temperature_port = await self.adapter_service.get_miner_feature_port(
            temp_miner, MinerFeatureType.HASHBOARD_MONITORING
        )
        current_hashboards = []
        if temperature_port and isinstance(temperature_port, HashboardMonitorPort):
            current_hashboards = await temperature_port.get_hashboards()

        internal_fan_port = await self.adapter_service.get_miner_feature_port(
            temp_miner, MinerFeatureType.FAN_SPEED_INTERNAL_MONITORING
        )
        internal_fan_speed = []
        if internal_fan_port and isinstance(internal_fan_port, InternalFanSpeedMonitorPort):
            internal_fan_speed = await internal_fan_port.get_internal_fan_speed()

        has_no_details = all(
            (
                current_status == MinerStatus.UNKNOWN,
                current_hashrate is None,
                current_power is None,
            )
        )

        if has_no_details:
            if self.logger:
                self.logger.warning(
                    "No details retrieved from controller "
                    f"{controller_id}. Check controller connectivity and configuration."
                )
            raise MinerControllerConfigurationError(
                "Failed to retrieve details from controller "
                f"{controller_id}. Check controller connectivity and configuration."
            )

        snapshot = MinerStateSnapshot(
            status=current_status,
            power_status=reading.power_status,
            mining_status=reading.mining_status,
            hash_rate=current_hashrate,
            power_consumption=current_power,
            hashboards=current_hashboards,
            internal_fan_speed=internal_fan_speed,
            blocks_found=blocks_found,
            system_uptime=system_uptime,
        )

        if self.logger:
            self.logger.debug(f"Retrieved miner details for controller {controller_id}")

        return snapshot

    async def get_controller_supported_features(self, controller_id: EntityId) -> List[MinerFeatureType]:
        """Get the feature types supported by a controller, without requiring a persisted miner.

        Resolves the controller adapter (via a temporary miner, like
        ``get_miner_details_from_controller``) and introspects its supported
        feature types. This allows the UI to preview/configure features before
        the miner is saved.
        """
        if self.logger:
            self.logger.info(f"Getting supported features for controller {controller_id}")

        # Build a temporary miner so the adapter service can resolve the controller
        temp_features = [MinerFeature(feature_type=ft, controller_id=controller_id) for ft in MinerFeatureType]
        temp_miner = Miner(
            name="Unknown",
            model="Unknown",
            hash_rate_max=None,
            power_consumption_max=None,
            active=True,
            features=temp_features,
        )

        adapter = await self.adapter_service.get_miner_controller_adapter(temp_miner, controller_id)
        if not adapter:
            raise MinerControllerConfigurationError(f"Could not initialize adapter for controller {controller_id}.")

        return list(adapter.supported_features())

    async def test_miner_controller_connection(self, controller: MinerController) -> MinerStateSnapshot:
        """Test the connection of a (possibly unsaved) miner controller.

        Builds a fresh adapter from the given controller entity (without persisting
        it) and queries it to verify it is reachable and properly configured.
        Returns a state snapshot on success, raises MinerControllerConfigurationError
        if the controller can not be reached or returns no usable data.
        """
        if self.logger:
            self.logger.info(f"Testing connection for miner controller '{controller.name}' ({controller.adapter_type})")

        # Build a temporary miner so adapters that need miner attributes can be
        # instantiated. Defaults are used since no miner exists yet.
        temp_miner = Miner(
            name="Connection test",
            model="Unknown",
            hash_rate_max=HashRate(1, "TH/s"),
            power_consumption_max=Watts(1.0),
            active=True,
            features=[],
        )

        adapter = await self.adapter_service.build_miner_controller_adapter(temp_miner, controller)

        if adapter is None:
            raise MinerControllerConfigurationError(
                "Unable to initialize the controller. Check the configuration and try again."
            )

        power_status: Optional[PowerStatus] = None
        if isinstance(adapter, PowerStatusMonitorPort):
            power_status = await adapter.get_power_status()

        mining_status: Optional[MiningStatus] = None
        if isinstance(adapter, MiningStatusMonitorPort):
            mining_status = await adapter.get_mining_status()

        current_status = derive_miner_status(power_status, mining_status)

        current_hashrate = None
        if isinstance(adapter, HashrateMonitorPort):
            current_hashrate = await adapter.get_hashrate()

        current_power = None
        if isinstance(adapter, PowerMonitorPort):
            current_power = await adapter.get_power()

        device_info = None
        if isinstance(adapter, DeviceInfoPort):
            device_info = await adapter.get_device_info()

        # The controller is considered reachable if it returns a determinate status
        # or any usable data (hashrate, power or device info).
        is_reachable = any(
            (
                current_status != MinerStatus.UNKNOWN,
                current_hashrate is not None,
                current_power is not None,
                device_info is not None,
            )
        )

        if not is_reachable:
            if self.logger:
                self.logger.warning(
                    f"Connection test failed for controller '{controller.name}'. No response from the device."
                )
            raise MinerControllerConfigurationError(
                "No response from the device. Check the address, port and credentials."
            )

        snapshot = MinerStateSnapshot(
            status=current_status,
            power_status=power_status or PowerStatus.UNKNOWN,
            mining_status=mining_status or MiningStatus.UNKNOWN,
            hash_rate=current_hashrate,
            power_consumption=current_power,
        )

        if self.logger:
            self.logger.debug(f"Connection test succeeded for controller '{controller.name}'")

        return snapshot
