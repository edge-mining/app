"""Unit tests for the decisional context built by OptimizationService."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from edge_mining.application.services.optimization_service import OptimizationService
from edge_mining.domain.energy.entities import EnergySource
from edge_mining.domain.optimization_unit.aggregate_roots import EnergyOptimizationUnit


@pytest.mark.asyncio
@pytest.mark.parametrize("has_energy_source", [True, False])
async def test_decisional_context_of_unit_without_miners(has_energy_source):
    """A unit without miners, with or without an energy source, still has a decisional context."""
    source = EnergySource(name="source") if has_energy_source else None
    unit = EnergyOptimizationUnit(name="unit", energy_source_id=source.id if source else None)
    unit_repo, source_repo = MagicMock(), MagicMock()
    unit_repo.get_by_id.return_value = unit
    source_repo.get_by_id.return_value = source
    service = OptimizationService(
        optimization_unit_repo=unit_repo,
        energy_source_repo=source_repo,
        policy_repo=MagicMock(),
        miner_repo=MagicMock(),
        home_loads_repo=MagicMock(),
        adapter_service=AsyncMock(),
        sun_factory=MagicMock(),
    )

    context = await service.get_decisional_context(unit.id)

    assert context.energy_source is source
    assert context.energy_state is None
    assert context.miner is None
    assert context.miner_state is None
