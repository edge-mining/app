"""Bootstrap operations"""

import os
from typing import Optional

from edge_mining.adapters.domain.energy.repositories import (
    InMemoryEnergyMonitorRepository,
    InMemoryEnergySourceRepository,
    SqlAlchemyEnergyMonitorRepository,
    SqlAlchemyEnergySourceRepository,
    SqliteEnergyMonitorRepository,
    SqliteEnergySourceRepository,
)
from edge_mining.adapters.domain.forecast.repositories import (
    InMemoryForecastProviderRepository,
    SqlAlchemyForecastProviderRepository,
    SqliteForecastProviderRepository,
)
from edge_mining.adapters.domain.home_load.repositories import (
    InMemoryEnergyLoadForecastProviderRepository,
    InMemoryEnergyLoadHistoryProviderRepository,
    InMemoryEnergyLoadHistoryRepository,
    InMemoryHomeLoadsProfileRepository,
    InMemoryLoadConsumptionModelRepository,
    SqlAlchemyEnergyLoadForecastProviderRepository,
    SqlAlchemyEnergyLoadHistoryProviderRepository,
    SqlAlchemyEnergyLoadHistoryRepository,
    SqlAlchemyHomeLoadsProfileRepository,
    SqlAlchemyLoadConsumptionModelRepository,
    SqliteEnergyLoadForecastProviderRepository,
    SqliteEnergyLoadHistoryProviderRepository,
    SqliteEnergyLoadHistoryRepository,
    SqliteHomeLoadsProfileRepository,
    SqliteLoadConsumptionModelRepository,
)
from edge_mining.adapters.domain.miner.repositories import (
    InMemoryMinerControllerRepository,
    InMemoryMinerRepository,
    SqlAlchemyMinerControllerRepository,
    SqlAlchemyMinerRepository,
    SqliteMinerControllerRepository,
    SqliteMinerRepository,
)
from edge_mining.adapters.domain.notification.repositories import (
    InMemoryNotifierRepository,
    SqlAlchemyNotifierRepository,
    SqliteNotifierRepository,
)
from edge_mining.adapters.domain.optimization_unit.repositories import (
    InMemoryOptimizationUnitRepository,
    SqlAlchemyOptimizationUnitRepository,
    SqliteOptimizationUnitRepository,
)
from edge_mining.adapters.domain.performance.repositories import (
    InMemoryMiningPerformanceTrackerRepository,
    SqlAlchemyMiningPerformanceTrackerRepository,
    SqliteMiningPerformanceTrackerRepository,
)
from edge_mining.adapters.domain.policy.repositories import (
    InMemoryOptimizationPolicyRepository,
    SqlAlchemyOptimizationPolicyRepository,
    SqliteOptimizationPolicyRepository,
    YamlOptimizationPolicyRepository,
)
from edge_mining.adapters.domain.user.repositories import (
    InMemorySettingsRepository,
    SqlAlchemySettingsRepository,
    SqliteSettingsRepository,
)
from edge_mining.adapters.infrastructure.external_services.repositories import (
    InMemoryExternalServiceRepository,
    SqlAlchemyExternalServiceRepository,
    SqliteExternalServiceRepository,
)
from edge_mining.adapters.domain.automation.repositories import (
    InMemoryMinerActionHookRepository,
    SqlAlchemyMinerActionHookRepository,
)
from edge_mining.adapters.domain.climate.repositories import (
    InMemoryClimateMonitorRepository,
    InMemoryClimateZoneRepository,
    SqlAlchemyClimateMonitorRepository,
    SqlAlchemyClimateZoneRepository,
)
from edge_mining.adapters.infrastructure.persistence.sqlalchemy.base import BaseSQLAlchemyRepository
from edge_mining.adapters.infrastructure.persistence.sqlite import BaseSqliteRepository
from edge_mining.adapters.infrastructure.event_bus.in_memory_event_bus import InMemoryEventBus
from edge_mining.adapters.infrastructure.sun.factories import AstralSunFactory
from edge_mining.adapters.infrastructure.system.handlers import SystemConfigurationHandler
from edge_mining.application.interfaces import SunFactoryInterface
from edge_mining.application.services.adapter_service import AdapterService
from edge_mining.application.services.configuration_service import ConfigurationService
from edge_mining.application.services.home_load_history_service import HomeLoadHistoryService
from edge_mining.application.services.load_forecast_training_service import LoadForecastModelTrainingService
from edge_mining.application.services.miner_action_hook_service import MinerActionHookService
from edge_mining.domain.automation.ports import MinerActionHookRepository
from edge_mining.application.services.miner_action_notifications import MinerActionNotificationHandler
from edge_mining.application.services.miner_action_service import MinerActionService
from edge_mining.application.services.optimization_service import OptimizationService
from edge_mining.domain.energy.ports import (
    EnergyMonitorRepository,
    EnergySourceRepository,
)
from edge_mining.domain.forecast.ports import ForecastProviderRepository
from edge_mining.domain.home_load.ports import (
    EnergyLoadForecastProviderRepository,
    EnergyLoadHistoryProviderRepository,
    EnergyLoadHistoryRepository,
    HomeLoadsProfileRepository,
    LoadConsumptionModelRepository,
)
from edge_mining.domain.miner.ports import MinerControllerRepository, MinerRepository
from edge_mining.domain.notification.ports import NotifierRepository
from edge_mining.domain.optimization_unit.ports import EnergyOptimizationUnitRepository
from edge_mining.domain.performance.ports import MiningPerformanceTrackerRepository
from edge_mining.domain.policy.ports import OptimizationPolicyRepository
from edge_mining.shared.external_services.ports import ExternalServiceRepository
from edge_mining.shared.infrastructure import PersistenceSettings, Services
from edge_mining.shared.logging.port import LoggerPort
from edge_mining.shared.settings.common import PersistenceAdapter
from edge_mining.shared.settings.ports import SettingsRepository
from edge_mining.shared.settings.settings import AppSettings
from edge_mining.shared.timezone import set_timezone


def configure_persistence(logger: LoggerPort, settings: AppSettings) -> PersistenceSettings:
    """
    Configures the persistence layer based on the settings.
    """
    logger.debug("Configuring persistence...")

    persistence_adapter: PersistenceAdapter = PersistenceAdapter(settings.persistence_adapter)
    policies_persistence_adapter: PersistenceAdapter = PersistenceAdapter(settings.policies_persistence_adapter)

    # Initialize SQLite DB base repository if needed
    sqlite_db: Optional[BaseSqliteRepository] = None
    if PersistenceAdapter.SQLITE in [
        persistence_adapter,
        policies_persistence_adapter,
    ]:
        db_path = settings.db_path
        db_dir = os.path.dirname(db_path)
        if db_dir and not os.path.exists(db_dir):
            logger.debug(f"Creating database directory: {db_dir}")
            os.makedirs(db_dir, exist_ok=True)

        logger.debug(f"Using SQLite persistence adapter (DB: {db_path}).")
        sqlite_db = BaseSqliteRepository(db_path=db_path, logger=logger)

    # Initialize SQLAlchemy DB base repository if needed
    sqlalchemy_db: Optional[BaseSQLAlchemyRepository] = None
    if PersistenceAdapter.SQLALCHEMY in [
        persistence_adapter,
        policies_persistence_adapter,
    ]:
        db_url = settings.db_path
        if db_url.startswith("sqlite:///"):
            db_dir = os.path.dirname(db_url.replace("sqlite:///", ""))
            if db_dir and not os.path.exists(db_dir):
                logger.debug(f"Creating database directory: {db_dir}")
                os.makedirs(db_dir, exist_ok=True)

        logger.debug(f"Using SQLAlchemy persistence adapter (DB URL: {db_url}).")
        sqlalchemy_db = BaseSQLAlchemyRepository(
            db_path=db_url,
            logger=logger,
            run_migrations=settings.run_migrations_on_startup,
            backup_before_migration=settings.backup_before_migration,
        )

        # Initialize database schema (migrations + tables)
        sqlalchemy_db.initialize_database()

    # Initialize repositories based on the selected persistence adapter
    energy_source_repo: EnergySourceRepository
    energy_monitor_repo: EnergyMonitorRepository
    miner_repo: MinerRepository
    miner_controller_repo: MinerControllerRepository
    forecast_provider_repo: ForecastProviderRepository
    notifier_repo: NotifierRepository
    mining_performance_tracker_repo: MiningPerformanceTrackerRepository
    settings_repo: SettingsRepository
    home_profile_repo: HomeLoadsProfileRepository
    energy_load_forecast_provider_repo: EnergyLoadForecastProviderRepository
    energy_load_history_provider_repo: EnergyLoadHistoryProviderRepository
    home_load_history_repo: EnergyLoadHistoryRepository
    load_consumption_model_repo: LoadConsumptionModelRepository
    optimization_unit_repo: EnergyOptimizationUnitRepository
    external_service_repo: ExternalServiceRepository

    if persistence_adapter == PersistenceAdapter.IN_MEMORY:
        # Pre-populate in-memory repos with some test data
        # (used for debug or development)
        energy_source_repo = InMemoryEnergySourceRepository()
        energy_monitor_repo = InMemoryEnergyMonitorRepository()
        miner_repo = InMemoryMinerRepository()
        miner_controller_repo = InMemoryMinerControllerRepository()
        forecast_provider_repo = InMemoryForecastProviderRepository()
        notifier_repo = InMemoryNotifierRepository()
        mining_performance_tracker_repo = InMemoryMiningPerformanceTrackerRepository()
        settings_repo = InMemorySettingsRepository()
        home_profile_repo = InMemoryHomeLoadsProfileRepository()
        energy_load_forecast_provider_repo = InMemoryEnergyLoadForecastProviderRepository()
        energy_load_history_provider_repo = InMemoryEnergyLoadHistoryProviderRepository()
        home_load_history_repo = InMemoryEnergyLoadHistoryRepository()
        load_consumption_model_repo = InMemoryLoadConsumptionModelRepository()
        optimization_unit_repo = InMemoryOptimizationUnitRepository()
        external_service_repo = InMemoryExternalServiceRepository()
        climate_zone_repo = InMemoryClimateZoneRepository()
        climate_monitor_repo = InMemoryClimateMonitorRepository()
        miner_action_hook_repo: MinerActionHookRepository = InMemoryMinerActionHookRepository()

        logger.debug("Using InMemory persistence adapters.")
    elif persistence_adapter == PersistenceAdapter.SQLITE:
        if not sqlite_db:
            raise ValueError(
                "SQLite DB repository is not initialized. Ensure that the persistence adapter is set to SQLITE."
            )

        # Instantiate all SQLite repositories passing the DB base

        energy_source_repo = SqliteEnergySourceRepository(db=sqlite_db)
        energy_monitor_repo = SqliteEnergyMonitorRepository(db=sqlite_db)
        miner_repo = SqliteMinerRepository(db=sqlite_db)
        miner_controller_repo = SqliteMinerControllerRepository(db=sqlite_db)
        forecast_provider_repo = SqliteForecastProviderRepository(db=sqlite_db)
        notifier_repo = SqliteNotifierRepository(db=sqlite_db)
        mining_performance_tracker_repo = SqliteMiningPerformanceTrackerRepository(db=sqlite_db)
        settings_repo = SqliteSettingsRepository(db=sqlite_db)
        home_profile_repo = SqliteHomeLoadsProfileRepository(db=sqlite_db)
        energy_load_forecast_provider_repo = SqliteEnergyLoadForecastProviderRepository(db=sqlite_db)
        energy_load_history_provider_repo = SqliteEnergyLoadHistoryProviderRepository(db=sqlite_db)
        home_load_history_repo = SqliteEnergyLoadHistoryRepository(db=sqlite_db)
        load_consumption_model_repo = SqliteLoadConsumptionModelRepository(db=sqlite_db)
        optimization_unit_repo = SqliteOptimizationUnitRepository(db=sqlite_db)
        external_service_repo = SqliteExternalServiceRepository(db=sqlite_db)
        climate_zone_repo = InMemoryClimateZoneRepository()
        climate_monitor_repo = InMemoryClimateMonitorRepository()
        miner_action_hook_repo = InMemoryMinerActionHookRepository()

        # user_repo: UserRepository = SqliteUserRepository(
        #   db_path=db_path, logger=logger
        # ) # If implemented
    elif persistence_adapter == PersistenceAdapter.SQLALCHEMY:
        if not sqlalchemy_db:
            raise ValueError(
                "SQLAlchemy DB repository is not initialized. Ensure that the persistence adapter is set to SQLALCHEMY."
            )

        # Instantiate all SQLAlchemy repositories passing the DB base
        energy_source_repo = SqlAlchemyEnergySourceRepository(db=sqlalchemy_db)
        energy_monitor_repo = SqlAlchemyEnergyMonitorRepository(db=sqlalchemy_db)
        miner_repo = SqlAlchemyMinerRepository(db=sqlalchemy_db)
        miner_controller_repo = SqlAlchemyMinerControllerRepository(db=sqlalchemy_db)
        forecast_provider_repo = SqlAlchemyForecastProviderRepository(db=sqlalchemy_db)
        notifier_repo = SqlAlchemyNotifierRepository(db=sqlalchemy_db)
        mining_performance_tracker_repo = SqlAlchemyMiningPerformanceTrackerRepository(db=sqlalchemy_db)
        settings_repo = SqlAlchemySettingsRepository(db=sqlalchemy_db)
        home_profile_repo = SqlAlchemyHomeLoadsProfileRepository(db=sqlalchemy_db)
        energy_load_forecast_provider_repo = SqlAlchemyEnergyLoadForecastProviderRepository(db=sqlalchemy_db)
        energy_load_history_provider_repo = SqlAlchemyEnergyLoadHistoryProviderRepository(db=sqlalchemy_db)
        home_load_history_repo = SqlAlchemyEnergyLoadHistoryRepository(db=sqlalchemy_db)
        load_consumption_model_repo = SqlAlchemyLoadConsumptionModelRepository(db=sqlalchemy_db)
        optimization_unit_repo = SqlAlchemyOptimizationUnitRepository(db=sqlalchemy_db)
        external_service_repo = SqlAlchemyExternalServiceRepository(db=sqlalchemy_db)
        climate_zone_repo = SqlAlchemyClimateZoneRepository(db=sqlalchemy_db)
        climate_monitor_repo = SqlAlchemyClimateMonitorRepository(db=sqlalchemy_db)
        miner_action_hook_repo = SqlAlchemyMinerActionHookRepository(db=sqlalchemy_db)

        # user_repo: UserRepository = SqliteUserRepository(
        #   db_path=db_path, logger=logger
        # ) # If implemented
    else:
        raise ValueError(f"Unsupported persistence_adapter: {settings.persistence_adapter}")

    # Initialize specific policies repositories based on the selected
    # persistence adapter
    policy_repo: OptimizationPolicyRepository
    if policies_persistence_adapter == PersistenceAdapter.IN_MEMORY:
        policy_repo = InMemoryOptimizationPolicyRepository()

        logger.debug("Using InMemory policies persistence adapter.")
    elif policies_persistence_adapter == PersistenceAdapter.SQLITE:
        if not sqlite_db:
            raise ValueError(
                "SQLite DB repository is not initialized. "
                "Ensure that the policies persistence adapter is set to SQLITE."
            )
        policy_repo = SqliteOptimizationPolicyRepository(db=sqlite_db)

        logger.debug("Using SQLite policies persistence adapter.")
    elif policies_persistence_adapter == PersistenceAdapter.SQLALCHEMY:
        if not sqlalchemy_db:
            raise ValueError(
                "SQLAlchemy DB repository is not initialized. "
                "Ensure that the policies persistence adapter is set to SQLALCHEMY."
            )
        policy_repo = SqlAlchemyOptimizationPolicyRepository(db=sqlalchemy_db)

        logger.debug("Using SQLAlchemy policies persistence adapter.")
    elif policies_persistence_adapter == PersistenceAdapter.YAML:
        policy_repo = YamlOptimizationPolicyRepository(policies_directory=settings.yaml_policies_dir, logger=logger)
        logger.debug("Using YAML policies persistence adapter.")

    persistence_settings: PersistenceSettings = PersistenceSettings(
        energy_source_repo=energy_source_repo,
        energy_monitor_repo=energy_monitor_repo,
        miner_repo=miner_repo,
        miner_controller_repo=miner_controller_repo,
        forecast_provider_repo=forecast_provider_repo,
        home_profile_repo=home_profile_repo,
        energy_load_forecast_provider_repo=energy_load_forecast_provider_repo,
        energy_load_history_provider_repo=energy_load_history_provider_repo,
        home_load_history_repo=home_load_history_repo,
        load_consumption_model_repo=load_consumption_model_repo,
        notifier_repo=notifier_repo,
        optimization_unit_repo=optimization_unit_repo,
        policy_repo=policy_repo,
        mining_performance_tracker_repo=mining_performance_tracker_repo,
        external_service_repo=external_service_repo,
        settings_repo=settings_repo,
        climate_zone_repo=climate_zone_repo,
        climate_monitor_repo=climate_monitor_repo,
        miner_action_hook_repo=miner_action_hook_repo,
    )

    return persistence_settings


def configure_dependencies(logger: LoggerPort, settings: AppSettings) -> Services:
    """
    Performs Dependency Injection - Creates instances of adapters and services.
    Returns the main application services.
    """

    logger.debug("Configuring dependencies...")

    # --- Persistence ---
    persistence_settings: PersistenceSettings = configure_persistence(logger, settings)

    logger.debug("Instantiating application services...")

    # --- Event Bus ---
    event_bus = InMemoryEventBus(logger)

    adapter_service = AdapterService(
        energy_monitor_repo=persistence_settings.energy_monitor_repo,
        miner_controller_repo=persistence_settings.miner_controller_repo,
        miner_repo=persistence_settings.miner_repo,
        notifier_repo=persistence_settings.notifier_repo,
        forecast_provider_repo=persistence_settings.forecast_provider_repo,
        energy_load_forecast_provider_repo=persistence_settings.energy_load_forecast_provider_repo,
        energy_load_history_provider_repo=persistence_settings.energy_load_history_provider_repo,
        home_load_history_repo=persistence_settings.home_load_history_repo,
        mining_performance_tracker_repo=persistence_settings.mining_performance_tracker_repo,
        external_service_repo=persistence_settings.external_service_repo,
        event_bus=event_bus,
        logger=logger,
        load_consumption_model_repo=persistence_settings.load_consumption_model_repo,
        climate_monitor_repo=persistence_settings.climate_monitor_repo,
    )

    config_service = ConfigurationService(
        persistence_settings=persistence_settings,
        event_bus=event_bus,
        logger=logger,
        adapter_service=adapter_service,
    )

    # --- System configuration (timezone, location) ---
    system_configuration = config_service.get_system_configuration()

    # Apply the configured timezone application-wide
    set_timezone(system_configuration.timezone)

    # --- Factories ---
    sun_factory: SunFactoryInterface = AstralSunFactory(
        latitude=system_configuration.latitude,
        longitude=system_configuration.longitude,
        timezone=system_configuration.timezone,
    )

    # Apply system configuration changes to ambient infrastructure at runtime
    system_configuration_handler = SystemConfigurationHandler(sun_factory=sun_factory, logger=logger)
    system_configuration_handler.subscribe(event_bus)

    # Hooks run before and after the actions on miners
    miner_action_hook_service = MinerActionHookService(
        adapter_service=adapter_service,
        hook_repo=persistence_settings.miner_action_hook_repo,
        miner_repo=persistence_settings.miner_repo,
        event_bus=event_bus,
        logger=logger,
    )
    miner_action_hook_service.subscribe(event_bus)

    miner_action_service = MinerActionService(
        adapter_service=adapter_service,
        miner_repo=persistence_settings.miner_repo,
        event_bus=event_bus,
        logger=logger,
        hook_service=miner_action_hook_service,
    )

    # Notifications for every completed miner action, manual or automatic
    miner_action_notification_handler = MinerActionNotificationHandler(
        adapter_service=adapter_service,
        optimization_unit_repo=persistence_settings.optimization_unit_repo,
        logger=logger,
    )
    miner_action_notification_handler.subscribe(event_bus)

    optimization_service = OptimizationService(
        optimization_unit_repo=persistence_settings.optimization_unit_repo,
        energy_source_repo=persistence_settings.energy_source_repo,
        policy_repo=persistence_settings.policy_repo,
        miner_repo=persistence_settings.miner_repo,
        home_loads_repo=persistence_settings.home_profile_repo,
        adapter_service=adapter_service,
        sun_factory=sun_factory,
        event_bus=event_bus,
        logger=logger,
        forecast_mix_alpha=settings.forecast_mix_alpha,
        forecast_mix_beta=settings.forecast_mix_beta,
        climate_zone_repo=persistence_settings.climate_zone_repo,
        miner_action_service=miner_action_service,
    )

    home_load_history_service = HomeLoadHistoryService(
        home_loads_repo=persistence_settings.home_profile_repo,
        home_load_history_repo=persistence_settings.home_load_history_repo,
        adapter_service=adapter_service,
        event_bus=event_bus,
        logger=logger,
    )

    load_forecast_training_service = LoadForecastModelTrainingService(
        home_loads_repo=persistence_settings.home_profile_repo,
        history_repo=persistence_settings.home_load_history_repo,
        model_repo=persistence_settings.load_consumption_model_repo,
        logger=logger,
    )

    services = Services(
        adapter_service=adapter_service,
        optimization_service=optimization_service,
        miner_action_service=miner_action_service,
        miner_action_hook_service=miner_action_hook_service,
        configuration_service=config_service,
        home_load_history_service=home_load_history_service,
        load_forecast_training_service=load_forecast_training_service,
        event_bus=event_bus,
    )

    logger.debug("Dependency configuration complete.")
    return services
