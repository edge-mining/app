"""Convert generic socket miner controllers into Home Assistant miner controllers

The generic smart socket controller is replaced by the Home Assistant controller,
whose configuration maps each miner feature to an entity. Existing socket
controllers keep their ID, so the miner features that reference them, with their
priorities, stay valid.

Revision ID: h8c9d0e1f2a3
Revises: g7b8c9d0e1f2
Create Date: 2026-12-16 12:00:00.000000

"""

import json
import logging
from typing import Optional, Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "h8c9d0e1f2a3"
down_revision: Union[str, None] = "g7b8c9d0e1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Literal values on purpose: the migration must not depend on application code that may change later.
OLD_ADAPTER_TYPE = "generic_socket_home_assistant_api"
NEW_ADAPTER_TYPE = "home_assistant_api"

POWER_CONTROL = "power_control"
POWER_STATUS_MONITORING = "power_status_monitoring"
POWER_MONITORING = "power_monitoring"

logger = logging.getLogger("alembic.runtime.migration")


def _socket_to_features(config: dict) -> dict:
    """The Home Assistant controller configuration equivalent to a socket configuration."""
    entity_switch = str(config.get("entity_switch") or "").strip()
    entity_power = str(config.get("entity_power") or "").strip()
    unit_power = str(config.get("unit_power") or "").strip() or None

    features = []
    if entity_switch:
        features.append({"feature_type": POWER_CONTROL, "entity_id": entity_switch, "unit": None})
        features.append({"feature_type": POWER_STATUS_MONITORING, "entity_id": entity_switch, "unit": None})
    if entity_power:
        features.append({"feature_type": POWER_MONITORING, "entity_id": entity_power, "unit": unit_power})
    return {"features": features}


def _features_to_socket(config: dict) -> Optional[dict]:
    """The socket configuration equivalent to a Home Assistant configuration, if it can express it.

    Only a controller mapping power control, power status (on the same entity)
    and power consumption, and nothing else, fits a socket controller.
    """
    by_type = {item.get("feature_type"): item for item in config.get("features", []) if isinstance(item, dict)}
    if set(by_type) != {POWER_CONTROL, POWER_STATUS_MONITORING, POWER_MONITORING}:
        return None
    if by_type[POWER_CONTROL].get("entity_id") != by_type[POWER_STATUS_MONITORING].get("entity_id"):
        return None
    return {
        "entity_switch": by_type[POWER_CONTROL].get("entity_id"),
        "entity_power": by_type[POWER_MONITORING].get("entity_id"),
        "unit_power": by_type[POWER_MONITORING].get("unit") or "W",
    }


def _convert(from_type: str, to_type: str, convert) -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, name, config FROM miner_controllers WHERE adapter_type = :adapter_type"),
        {"adapter_type": from_type},
    ).fetchall()

    for row in rows:
        try:
            config = json.loads(row.config) if row.config else {}
            new_config = convert(config)
        except (TypeError, ValueError) as e:
            logger.warning(f"Miner controller '{row.name}' ({row.id}): unreadable configuration, left unchanged: {e}")
            continue

        if new_config is None:
            logger.warning(
                f"Miner controller '{row.name}' ({row.id}): configuration cannot be converted, left unchanged."
            )
            continue

        bind.execute(
            sa.text("UPDATE miner_controllers SET adapter_type = :adapter_type, config = :config WHERE id = :id"),
            {"adapter_type": to_type, "config": json.dumps(new_config), "id": row.id},
        )
        logger.info(f"Miner controller '{row.name}' ({row.id}) converted from {from_type} to {to_type}.")


def upgrade() -> None:
    _convert(OLD_ADAPTER_TYPE, NEW_ADAPTER_TYPE, _socket_to_features)


def downgrade() -> None:
    _convert(NEW_ADAPTER_TYPE, OLD_ADAPTER_TYPE, _features_to_socket)
