"""API Router for the hooks run around the actions on miners."""

from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from edge_mining.adapters.domain.automation.schemas import (
    HookExecutionReportSchema,
    MinerActionHookCreateSchema,
    MinerActionHookSchema,
)
from edge_mining.adapters.infrastructure.api.setup import get_miner_action_hook_service
from edge_mining.application.interfaces import MinerActionHookServiceInterface
from edge_mining.domain.automation.exceptions import InvalidMinerActionHookError, MinerActionHookNotFoundError
from edge_mining.domain.common import EntityId
from edge_mining.domain.miner.common import MinerAction
from edge_mining.domain.miner.exceptions import MinerNotFoundError

router = APIRouter()

HookService = Annotated[MinerActionHookServiceInterface, Depends(get_miner_action_hook_service)]


def _http_error(e: Exception) -> HTTPException:
    if isinstance(e, HTTPException):
        return e
    if isinstance(e, (MinerActionHookNotFoundError, MinerNotFoundError)):
        return HTTPException(status_code=404, detail=str(e))
    if isinstance(e, InvalidMinerActionHookError):
        return HTTPException(status_code=422, detail=str(e))
    return HTTPException(status_code=500, detail=str(e))


@router.get("/miner-hooks", response_model=List[MinerActionHookSchema])
async def get_all_miner_hooks(hook_service: HookService) -> List[MinerActionHookSchema]:
    """Get the hooks of every miner."""
    try:
        return [MinerActionHookSchema.from_model(h) for h in hook_service.list_hooks()]
    except Exception as e:
        raise _http_error(e) from e


@router.get("/miners/{miner_id}/hooks", response_model=List[MinerActionHookSchema])
async def get_miner_hooks(miner_id: EntityId, hook_service: HookService) -> List[MinerActionHookSchema]:
    """Get the hooks of a miner."""
    try:
        return [MinerActionHookSchema.from_model(h) for h in hook_service.list_hooks(miner_id)]
    except Exception as e:
        raise _http_error(e) from e


@router.post("/miners/{miner_id}/hooks", response_model=MinerActionHookSchema)
async def add_miner_hook(
    miner_id: EntityId, hook: MinerActionHookCreateSchema, hook_service: HookService
) -> MinerActionHookSchema:
    """Create a hook on a miner."""
    try:
        created = hook_service.add_hook(
            miner_id=miner_id,
            name=hook.name,
            trigger=hook.trigger.to_model(),
            steps=[s.to_model() for s in hook.steps],
            enabled=hook.enabled,
        )
        return MinerActionHookSchema.from_model(created)
    except Exception as e:
        raise _http_error(e) from e


@router.get("/miner-hooks/{hook_id}", response_model=MinerActionHookSchema)
async def get_miner_hook(hook_id: EntityId, hook_service: HookService) -> MinerActionHookSchema:
    """Get a hook."""
    try:
        return MinerActionHookSchema.from_model(hook_service.get_hook(hook_id))
    except Exception as e:
        raise _http_error(e) from e


@router.put("/miner-hooks/{hook_id}", response_model=MinerActionHookSchema)
async def update_miner_hook(
    hook_id: EntityId, hook: MinerActionHookCreateSchema, hook_service: HookService
) -> MinerActionHookSchema:
    """Replace the definition of a hook."""
    try:
        updated = hook_service.update_hook(
            hook_id=hook_id,
            name=hook.name,
            trigger=hook.trigger.to_model(),
            steps=[s.to_model() for s in hook.steps],
            enabled=hook.enabled,
        )
        return MinerActionHookSchema.from_model(updated)
    except Exception as e:
        raise _http_error(e) from e


@router.delete("/miner-hooks/{hook_id}", response_model=MinerActionHookSchema)
async def delete_miner_hook(hook_id: EntityId, hook_service: HookService) -> MinerActionHookSchema:
    """Delete a hook."""
    try:
        return MinerActionHookSchema.from_model(hook_service.remove_hook(hook_id))
    except Exception as e:
        raise _http_error(e) from e


@router.post("/miner-hooks/{hook_id}/dry-run", response_model=HookExecutionReportSchema)
async def dry_run_miner_hook(
    hook_id: EntityId, hook_service: HookService, action: Optional[MinerAction] = None
) -> HookExecutionReportSchema:
    """Check a hook without commanding the devices, sending messages or waiting.

    The action defaults to the first one of the hook trigger.
    """
    try:
        return HookExecutionReportSchema.from_model(await hook_service.dry_run(hook_id, action))
    except Exception as e:
        raise _http_error(e) from e
