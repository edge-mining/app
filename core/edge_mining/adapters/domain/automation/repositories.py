"""Repositories of the Automation domain."""

import copy
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import delete, insert, select, update
from sqlalchemy.engine import Row

from edge_mining.adapters.domain.automation.serialization import (
    run_from_dict,
    run_to_dict,
    step_from_dict,
    step_to_dict,
    trigger_from_dict,
    trigger_to_dict,
)
from edge_mining.adapters.domain.automation.tables import miner_action_hooks_table
from edge_mining.adapters.infrastructure.persistence.sqlalchemy.base import BaseSQLAlchemyRepository
from edge_mining.domain.automation.aggregate_roots import MinerActionHook
from edge_mining.domain.automation.exceptions import MinerActionHookNotFoundError
from edge_mining.domain.automation.ports import MinerActionHookRepository
from edge_mining.domain.automation.value_objects import HookRun
from edge_mining.domain.common import EntityId


class InMemoryMinerActionHookRepository(MinerActionHookRepository):
    """In-memory implementation of MinerActionHookRepository."""

    def __init__(self) -> None:
        self._hooks: Dict[EntityId, MinerActionHook] = {}

    def add(self, hook: MinerActionHook) -> None:
        self._hooks[hook.id] = copy.deepcopy(hook)

    def get_by_id(self, hook_id: EntityId) -> Optional[MinerActionHook]:
        hook = self._hooks.get(hook_id)
        return copy.deepcopy(hook) if hook else None

    def get_all(self) -> List[MinerActionHook]:
        return [copy.deepcopy(h) for h in self._hooks.values()]

    def get_by_miner_id(self, miner_id: EntityId) -> List[MinerActionHook]:
        return [copy.deepcopy(h) for h in self._hooks.values() if h.miner_id == miner_id]

    def update(self, hook: MinerActionHook) -> None:
        stored = self._hooks.get(hook.id)
        if stored is None:
            raise MinerActionHookNotFoundError(f"Hook with ID {hook.id} not found.")
        updated = copy.deepcopy(hook)
        updated.last_run = stored.last_run
        self._hooks[hook.id] = updated

    def save_last_run(self, hook_id: EntityId, run: HookRun) -> None:
        stored = self._hooks.get(hook_id)
        if stored is not None:
            stored.last_run = run

    def remove(self, hook_id: EntityId) -> None:
        self._hooks.pop(hook_id, None)

    def remove_by_miner_id(self, miner_id: EntityId) -> None:
        for hook_id in [h.id for h in self._hooks.values() if h.miner_id == miner_id]:
            del self._hooks[hook_id]


class SqlAlchemyMinerActionHookRepository(MinerActionHookRepository):
    """SQLAlchemy implementation of MinerActionHookRepository."""

    def __init__(self, db: BaseSQLAlchemyRepository):
        self._db = db

    @staticmethod
    def _values(hook: MinerActionHook) -> Dict[str, Any]:
        return {
            "miner_id": str(hook.miner_id),
            "name": hook.name,
            "enabled": hook.enabled,
            "trigger": json.dumps(trigger_to_dict(hook.trigger)),
            "steps": json.dumps([step_to_dict(s) for s in hook.steps]),
        }

    @staticmethod
    def _to_hook(row: Row) -> MinerActionHook:
        hook_id = EntityId(uuid.UUID(row.id))
        last_run: Optional[HookRun] = None
        if row.last_run:
            try:
                last_run = run_from_dict(json.loads(row.last_run), hook_id, row.name)
            except (ValueError, KeyError, TypeError):
                last_run = None
        return MinerActionHook(
            id=hook_id,
            miner_id=EntityId(uuid.UUID(row.miner_id)),
            name=row.name,
            enabled=bool(row.enabled),
            trigger=trigger_from_dict(json.loads(row.trigger)),
            steps=[step_from_dict(s) for s in json.loads(row.steps)],
            last_run=last_run,
        )

    def _query(self, *where: Any) -> List[MinerActionHook]:
        session = self._db.get_session()
        statement = select(miner_action_hooks_table).where(*where).order_by(miner_action_hooks_table.c.created_at)
        return [self._to_hook(row) for row in session.execute(statement)]

    def add(self, hook: MinerActionHook) -> None:
        session = self._db.get_session()
        session.execute(
            insert(miner_action_hooks_table).values(
                id=str(hook.id), created_at=datetime.now(timezone.utc), **self._values(hook)
            )
        )
        session.commit()

    def get_by_id(self, hook_id: EntityId) -> Optional[MinerActionHook]:
        hooks = self._query(miner_action_hooks_table.c.id == str(hook_id))
        return hooks[0] if hooks else None

    def get_all(self) -> List[MinerActionHook]:
        return self._query()

    def get_by_miner_id(self, miner_id: EntityId) -> List[MinerActionHook]:
        return self._query(miner_action_hooks_table.c.miner_id == str(miner_id))

    def update(self, hook: MinerActionHook) -> None:
        session = self._db.get_session()
        result = session.execute(
            update(miner_action_hooks_table)
            .where(miner_action_hooks_table.c.id == str(hook.id))
            .values(**self._values(hook))
        )
        session.commit()
        if result.rowcount == 0:  # type: ignore[attr-defined]
            raise MinerActionHookNotFoundError(f"Hook with ID {hook.id} not found.")

    def save_last_run(self, hook_id: EntityId, run: HookRun) -> None:
        session = self._db.get_session()
        session.execute(
            update(miner_action_hooks_table)
            .where(miner_action_hooks_table.c.id == str(hook_id))
            .values(last_run=json.dumps(run_to_dict(run)))
        )
        session.commit()

    def remove(self, hook_id: EntityId) -> None:
        session = self._db.get_session()
        session.execute(delete(miner_action_hooks_table).where(miner_action_hooks_table.c.id == str(hook_id)))
        session.commit()

    def remove_by_miner_id(self, miner_id: EntityId) -> None:
        session = self._db.get_session()
        session.execute(delete(miner_action_hooks_table).where(miner_action_hooks_table.c.miner_id == str(miner_id)))
        session.commit()
