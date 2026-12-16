"""Integration tests for the SQLAlchemy repository of the miner action hooks."""

import uuid
from datetime import datetime, timezone

import pytest

from edge_mining.adapters.domain.automation.repositories import SqlAlchemyMinerActionHookRepository
from edge_mining.adapters.domain.miner.repositories import SqlAlchemyMinerRepository
from edge_mining.adapters.infrastructure.persistence.sqlalchemy.base import BaseSQLAlchemyRepository
from edge_mining.domain.automation.aggregate_roots import MinerActionHook
from edge_mining.domain.automation.common import (
    ComparisonOperator,
    FailurePolicy,
    FeatureCommand,
    HookOriginFilter,
    HookPhase,
    HookReading,
    HookStepType,
    StepOutcomeStatus,
)
from edge_mining.domain.automation.value_objects import (
    HookExecutionReport,
    HookRun,
    HookStep,
    HookStepOutcome,
    HookTrigger,
)
from edge_mining.domain.miner.aggregate_roots import Miner
from edge_mining.domain.miner.common import ActionOriginType, MinerAction


class TestSqlAlchemyMinerActionHookRepository:
    @pytest.fixture
    def repository(self, sqlalchemy_repo: BaseSQLAlchemyRepository) -> SqlAlchemyMinerActionHookRepository:
        return SqlAlchemyMinerActionHookRepository(db=sqlalchemy_repo)

    @pytest.fixture
    def miner(self, sqlalchemy_repo: BaseSQLAlchemyRepository) -> Miner:
        miner = Miner(name="S19", active=True)
        SqlAlchemyMinerRepository(db=sqlalchemy_repo).add(miner)
        return miner

    def make_hook(self, miner: Miner, name: str = "Fan") -> MinerActionHook:
        return MinerActionHook(
            miner_id=miner.id,
            name=name,
            trigger=HookTrigger(
                actions=(MinerAction.START, MinerAction.RESUME),
                phase=HookPhase.BEFORE,
                origin=HookOriginFilter.AUTOMATIC,
                optimization_unit_id=uuid.uuid4(),
            ),
            steps=[
                HookStep(
                    type=HookStepType.FEATURE_COMMAND,
                    command=FeatureCommand.EXTERNAL_FAN_SPEED,
                    speed_percent=70,
                    delay_seconds=5,
                    on_failure=FailurePolicy.ABORT_ACTION,
                ),
                HookStep(
                    type=HookStepType.WAIT_UNTIL,
                    reading=HookReading.OUTLET_TEMPERATURE,
                    operator=ComparisonOperator.LTE,
                    threshold=40.5,
                    timeout_seconds=120,
                ),
                HookStep(type=HookStepType.NOTIFY, notifier_id=uuid.uuid4(), message="{miner} started"),
            ],
        )

    def test_round_trip(self, repository: SqlAlchemyMinerActionHookRepository, miner: Miner):
        hook = self.make_hook(miner)
        repository.add(hook)
        assert repository.get_by_id(hook.id) == hook

    def test_update_and_list_by_miner(self, repository: SqlAlchemyMinerActionHookRepository, miner: Miner):
        first, second = self.make_hook(miner, "First"), self.make_hook(miner, "Second")
        repository.add(first)
        repository.add(second)
        second.enabled = False
        second.steps = second.steps[:1]
        repository.update(second)

        hooks = repository.get_by_miner_id(miner.id)
        assert [h.name for h in hooks] == ["First", "Second"]
        assert hooks[1] == second
        assert repository.get_by_miner_id(uuid.uuid4()) == []

    def test_remove(self, repository: SqlAlchemyMinerActionHookRepository, miner: Miner):
        first, second = self.make_hook(miner, "First"), self.make_hook(miner, "Second")
        repository.add(first)
        repository.add(second)
        repository.remove(first.id)
        assert repository.get_by_id(first.id) is None
        repository.remove_by_miner_id(miner.id)
        assert repository.get_all() == []

    def test_last_run_saved_apart_from_the_definition(
        self, repository: SqlAlchemyMinerActionHookRepository, miner: Miner
    ):
        hook = self.make_hook(miner)
        repository.add(hook)
        run = HookRun(
            ran_at=datetime(2026, 12, 16, 10, 30, tzinfo=timezone.utc),
            action=MinerAction.START,
            origin_type=ActionOriginType.OPTIMIZATION,
            report=HookExecutionReport(
                hook_id=hook.id,
                hook_name=hook.name,
                phase=HookPhase.BEFORE,
                outcomes=(
                    HookStepOutcome(
                        index=1, type=HookStepType.FEATURE_COMMAND, status=StepOutcomeStatus.FAILED, message="no fan"
                    ),
                ),
                aborted=True,
                abort_reason="step 1 failed, no fan",
            ),
        )
        repository.save_last_run(hook.id, run)
        assert repository.get_by_id(hook.id).last_run == run

        hook.name = "Renamed"
        repository.update(hook)
        stored = repository.get_by_id(hook.id)
        assert stored.name == "Renamed"
        assert stored.last_run is not None and stored.last_run.report.aborted
