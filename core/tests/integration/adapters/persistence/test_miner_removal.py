"""Integration tests for the removal of miners referenced by optimization units."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from edge_mining.adapters.domain.automation.repositories import SqlAlchemyMinerActionHookRepository
from edge_mining.adapters.domain.miner.repositories import SqlAlchemyMinerRepository
from edge_mining.adapters.domain.optimization_unit.repositories import SqlAlchemyOptimizationUnitRepository
from edge_mining.adapters.infrastructure.event_bus.in_memory_event_bus import InMemoryEventBus
from edge_mining.adapters.infrastructure.persistence.sqlalchemy.base import BaseSQLAlchemyRepository
from edge_mining.application.services.configuration_service import ConfigurationService
from edge_mining.application.services.miner_action_hook_service import MinerActionHookService
from edge_mining.domain.automation.common import FeatureCommand, HookPhase, HookStepType
from edge_mining.domain.automation.value_objects import HookStep, HookTrigger
from edge_mining.domain.miner.common import MinerAction
from edge_mining.domain.optimization_unit.aggregate_roots import EnergyOptimizationUnit


@pytest.mark.asyncio
@pytest.mark.parametrize("id_type", [uuid.UUID, str])
async def test_remove_miner_clears_optimization_unit_references(test_db_url: str, logger, id_type):
    """Removing a miner drops it from every unit, leaving the other miners in place."""
    BaseSQLAlchemyRepository._engine = None
    BaseSQLAlchemyRepository._SessionLocal = None
    db = BaseSQLAlchemyRepository(db_path=test_db_url, logger=logger, backup_before_migration=False)
    db.initialize_database()

    persistence = MagicMock()
    persistence.miner_repo = SqlAlchemyMinerRepository(db)
    persistence.optimization_unit_repo = SqlAlchemyOptimizationUnitRepository(db)
    service = ConfigurationService(persistence_settings=persistence, event_bus=AsyncMock(), logger=logger)

    removed = await service.add_miner(name="removed")
    kept = await service.add_miner(name="kept")
    shared = EnergyOptimizationUnit(name="shared", target_miner_ids=[removed.id, kept.id])
    single = EnergyOptimizationUnit(name="single", target_miner_ids=[removed.id])
    persistence.optimization_unit_repo.add(shared)
    persistence.optimization_unit_repo.add(single)

    await service.remove_miner(id_type(str(removed.id)))

    assert [miner.name for miner in service.list_miners()] == ["kept"]
    assert persistence.optimization_unit_repo.get_by_id(shared.id).target_miner_ids == [kept.id]
    assert persistence.optimization_unit_repo.get_by_id(single.id).target_miner_ids == []


@pytest.mark.asyncio
async def test_remove_miner_removes_its_hooks(test_db_url: str, logger):
    """Removing a miner removes the hooks defined on it, and only those."""
    BaseSQLAlchemyRepository._engine = None
    BaseSQLAlchemyRepository._SessionLocal = None
    db = BaseSQLAlchemyRepository(db_path=test_db_url, logger=logger, backup_before_migration=False)
    db.initialize_database()

    event_bus = InMemoryEventBus(logger=logger)
    persistence = MagicMock()
    persistence.miner_repo = SqlAlchemyMinerRepository(db)
    persistence.optimization_unit_repo = SqlAlchemyOptimizationUnitRepository(db)
    hook_repo = SqlAlchemyMinerActionHookRepository(db)
    service = ConfigurationService(persistence_settings=persistence, event_bus=event_bus, logger=logger)
    hooks = MinerActionHookService(
        adapter_service=MagicMock(), hook_repo=hook_repo, miner_repo=persistence.miner_repo, logger=logger
    )
    hooks.subscribe(event_bus)

    removed = await service.add_miner(name="removed")
    kept = await service.add_miner(name="kept")
    trigger = HookTrigger(actions=(MinerAction.STOP,), phase=HookPhase.AFTER)
    step = HookStep(type=HookStepType.FEATURE_COMMAND, command=FeatureCommand.EXTERNAL_FAN_OFF)
    hooks.add_hook(removed.id, "Fan", trigger, [step])
    kept_hook = hooks.add_hook(kept.id, "Fan", trigger, [step])

    await service.remove_miner(removed.id)

    assert [h.id for h in hook_repo.get_all()] == [kept_hook.id]
