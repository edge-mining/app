"""Integration tests for the removal of miners referenced by optimization units."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from edge_mining.adapters.domain.miner.repositories import SqlAlchemyMinerRepository
from edge_mining.adapters.domain.optimization_unit.repositories import SqlAlchemyOptimizationUnitRepository
from edge_mining.adapters.infrastructure.persistence.sqlalchemy.base import BaseSQLAlchemyRepository
from edge_mining.application.services.configuration_service import ConfigurationService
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
