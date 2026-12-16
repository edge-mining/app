"""Integration tests for the migration of generic socket controllers to Home Assistant controllers."""

import json

from alembic import command
from sqlalchemy import create_engine, text

from edge_mining.adapters.infrastructure.persistence.sqlalchemy.migrations import get_alembic_config

BEFORE = "g7b8c9d0e1f2"
AFTER = "h8c9d0e1f2a3"

SOCKET_ID = "11111111-1111-1111-1111-111111111111"
BROKEN_ID = "22222222-2222-2222-2222-222222222222"
PYASIC_ID = "33333333-3333-3333-3333-333333333333"
MINER_ID = "44444444-4444-4444-4444-444444444444"


def _insert_controller(conn, controller_id: str, adapter_type: str, config: str) -> None:
    conn.execute(
        text(
            "INSERT INTO miner_controllers (id, name, adapter_type, config, external_service_id) "
            "VALUES (:id, :name, :adapter_type, :config, NULL)"
        ),
        {
            "id": controller_id,
            "name": f"controller {controller_id[:4]}",
            "adapter_type": adapter_type,
            "config": config,
        },
    )


def _controller(conn, controller_id: str):
    return conn.execute(
        text("SELECT adapter_type, config FROM miner_controllers WHERE id = :id"), {"id": controller_id}
    ).one()


def _prepare(test_db_url: str):
    cfg = get_alembic_config(test_db_url)
    command.upgrade(cfg, BEFORE)
    engine = create_engine(test_db_url)
    with engine.begin() as conn:
        _insert_controller(
            conn,
            SOCKET_ID,
            "generic_socket_home_assistant_api",
            json.dumps(
                {"entity_switch": "switch.miner_plug", "entity_power": "sensor.miner_power", "unit_power": "kW"}
            ),
        )
        _insert_controller(conn, BROKEN_ID, "generic_socket_home_assistant_api", "{not json")
        _insert_controller(conn, PYASIC_ID, "pyasic", json.dumps({"ip": "192.168.1.10"}))
        conn.execute(
            text(
                "INSERT INTO miners (id, name, model, hash_rate_max, power_consumption_max, active) "
                "VALUES (:id, 'S19', NULL, NULL, NULL, 1)"
            ),
            {"id": MINER_ID},
        )
        conn.execute(
            text(
                "INSERT INTO miner_features (miner_id, controller_id, feature_type, priority, enabled) "
                "VALUES (:miner_id, :controller_id, 'power_control', 80, 1)"
            ),
            {"miner_id": MINER_ID, "controller_id": SOCKET_ID},
        )
    return cfg, engine


class TestGenericSocketToHomeAssistantMigration:
    """The socket controllers become Home Assistant controllers with the same entities."""

    def test_upgrade_converts_socket_controllers(self, test_db_url: str):
        cfg, engine = _prepare(test_db_url)

        command.upgrade(cfg, AFTER)

        with engine.connect() as conn:
            socket = _controller(conn, SOCKET_ID)
            assert socket.adapter_type == "home_assistant_api"
            assert json.loads(socket.config) == {
                "features": [
                    {"feature_type": "power_control", "entity_id": "switch.miner_plug", "unit": None},
                    {"feature_type": "power_status_monitoring", "entity_id": "switch.miner_plug", "unit": None},
                    {"feature_type": "power_monitoring", "entity_id": "sensor.miner_power", "unit": "kW"},
                ]
            }

            # Unreadable configurations and other controllers are left as they are.
            assert _controller(conn, BROKEN_ID).adapter_type == "generic_socket_home_assistant_api"
            assert _controller(conn, PYASIC_ID).adapter_type == "pyasic"

            # The miner feature keeps pointing at the controller, with its priority.
            feature = conn.execute(
                text("SELECT controller_id, priority FROM miner_features WHERE miner_id = :id"), {"id": MINER_ID}
            ).one()
            assert feature.controller_id == SOCKET_ID
            assert feature.priority == 80
        engine.dispose()

    def test_downgrade_restores_socket_controllers(self, test_db_url: str):
        cfg, engine = _prepare(test_db_url)
        command.upgrade(cfg, AFTER)

        command.downgrade(cfg, BEFORE)

        with engine.connect() as conn:
            socket = _controller(conn, SOCKET_ID)
            assert socket.adapter_type == "generic_socket_home_assistant_api"
            assert json.loads(socket.config) == {
                "entity_switch": "switch.miner_plug",
                "entity_power": "sensor.miner_power",
                "unit_power": "kW",
            }
        engine.dispose()

    def test_downgrade_keeps_controllers_a_socket_cannot_express(self, test_db_url: str):
        cfg, engine = _prepare(test_db_url)
        command.upgrade(cfg, AFTER)
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE miner_controllers SET config = :config WHERE id = :id"),
                {
                    "id": SOCKET_ID,
                    "config": json.dumps(
                        {"features": [{"feature_type": "external_fan_control", "entity_id": "switch.fan"}]}
                    ),
                },
            )

        command.downgrade(cfg, BEFORE)

        with engine.connect() as conn:
            assert _controller(conn, SOCKET_ID).adapter_type == "home_assistant_api"
        engine.dispose()
