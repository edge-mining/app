"""Fallback between the controllers that provide the same miner feature.

A miner feature can be provided by several controllers, each with its own priority.
``build_fallback_port`` wraps the adapters of the enabled controllers, ordered by
priority, into a single port of the same feature type: every call goes to the
first controller and moves on to the next one when it raises an error or gives
no answer.
"""

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Type

from edge_mining.domain.common import EntityId
from edge_mining.domain.miner.common import MinerFeatureType, MinerStatus, MiningStatus, PowerStatus
from edge_mining.domain.miner.ports import MinerFeaturePort
from edge_mining.shared.logging.port import LoggerPort


@dataclass(frozen=True)
class FeatureCandidate:
    """A controller adapter able to provide a feature."""

    controller_id: EntityId
    adapter: MinerFeaturePort


def is_no_answer(result: Any) -> bool:
    """Whether the result of a feature call means the controller gave no answer.

    No value, an unknown status (overall, power or mining), an empty list, or a control action reporting
    failure (False).
    """
    if result is None or result is False:
        return True
    if isinstance(result, MinerStatus):
        return result == MinerStatus.UNKNOWN
    if isinstance(result, PowerStatus):
        return result == PowerStatus.UNKNOWN
    if isinstance(result, MiningStatus):
        return result == MiningStatus.UNKNOWN
    if isinstance(result, (list, tuple)):
        return len(result) == 0
    return False


def _port_class_for(feature_type: MinerFeatureType) -> Type[MinerFeaturePort]:
    """The port class that declares the given feature type."""
    pending: List[type] = [MinerFeaturePort]
    while pending:
        cls = pending.pop()
        if cls is not MinerFeaturePort and cls.__dict__.get("feature_type") == feature_type:
            return cls
        pending.extend(cls.__subclasses__())
    raise ValueError(f"No port declares the feature {feature_type.value}")


class _FallbackPortBase:
    """Calls the candidates in order until one gives an answer."""

    def __init__(
        self,
        feature_type: MinerFeatureType,
        candidates: List[FeatureCandidate],
        miner_name: str,
        logger: Optional[LoggerPort] = None,
    ):
        self._feature_type = feature_type
        self._candidates = candidates
        self._miner_name = miner_name
        self._logger = logger

    @property
    def candidates(self) -> List[FeatureCandidate]:
        """The controllers tried, in priority order."""
        return list(self._candidates)

    async def _call(self, method: str, *args: Any, **kwargs: Any) -> Any:
        first_result: Any = None
        has_result = False
        first_error: Optional[BaseException] = None

        for index, candidate in enumerate(self._candidates):
            try:
                result = await getattr(candidate.adapter, method)(*args, **kwargs)
            except Exception as e:  # pylint: disable=broad-exception-caught
                if first_error is None:
                    first_error = e
                self._log_failure(candidate, method, f"error: {e}", index)
                continue

            if not is_no_answer(result):
                if index > 0 and self._logger:
                    self._logger.warning(
                        f"Feature {self._feature_type.value} of miner {self._miner_name}: "
                        f"{method} answered by fallback controller {candidate.controller_id}."
                    )
                return result

            if not has_result:
                first_result, has_result = result, True
            self._log_failure(candidate, method, "no answer", index)

        # Every controller failed: answer as the first one that did not raise,
        # otherwise raise the error of the first controller.
        if has_result or first_error is None:
            return first_result
        raise first_error

    def _log_failure(self, candidate: FeatureCandidate, method: str, reason: str, index: int) -> None:
        if not self._logger:
            return
        has_next = index + 1 < len(self._candidates)
        message = (
            f"Feature {self._feature_type.value} of miner {self._miner_name}: "
            f"{method} on controller {candidate.controller_id} failed ({reason})"
        )
        # Each attempt is a debug detail; a warning only when no controller answered.
        if has_next:
            self._logger.debug(f"{message}, trying the next controller.")
        else:
            self._logger.warning(f"{message}, no other controller left.")


_FALLBACK_CLASSES: Dict[MinerFeatureType, type] = {}


def _make_delegate(method: str) -> Callable[..., Any]:
    async def delegate(self: _FallbackPortBase, *args: Any, **kwargs: Any) -> Any:
        return await self._call(method, *args, **kwargs)  # pylint: disable=protected-access

    delegate.__name__ = method
    return delegate


def _fallback_class_for(feature_type: MinerFeatureType) -> type:
    """A class implementing the port of the feature by delegating with fallback.

    It subclasses the port, so ``isinstance`` checks on the port keep working.
    """
    if feature_type not in _FALLBACK_CLASSES:
        port_cls = _port_class_for(feature_type)
        methods = {name: _make_delegate(name) for name in getattr(port_cls, "__abstractmethods__", ())}
        _FALLBACK_CLASSES[feature_type] = type(f"Fallback{port_cls.__name__}", (_FallbackPortBase, port_cls), methods)
    return _FALLBACK_CLASSES[feature_type]


def build_fallback_port(
    feature_type: MinerFeatureType,
    candidates: List[FeatureCandidate],
    miner_name: str,
    logger: Optional[LoggerPort] = None,
) -> Optional[MinerFeaturePort]:
    """The port to use for a feature, given its candidates in priority order.

    No candidate gives None, a single one gives its adapter unchanged, several
    give a port that falls back from one to the next.
    """
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0].adapter
    cls = _fallback_class_for(feature_type)
    return cls(feature_type, candidates, miner_name, logger)  # type: ignore[no-any-return]
