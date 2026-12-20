"""Full config-flow/platform lifecycle and actual SQLite Recorder adapter."""

import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from homeassistant import loader
from homeassistant.auth import auth_manager_from_config
from homeassistant.bootstrap import async_load_base_functionality
from homeassistant.helpers.recorder import async_initialize_recorder
from homeassistant.setup import async_setup_component

from custom_components.adaptive_occupancy_simulator.config_flow import schema
from custom_components.adaptive_occupancy_simulator.const import DOMAIN


@pytest.fixture
async def installed(hass, config, unused_tcp_port, monkeypatch):
    # HTTP stays real, including authentication and websocket traffic. Only host
    # interface discovery is irrelevant to loopback tests and unavailable in
    # restricted containers that forbid ifaddr's network ioctl.
    monkeypatch.setattr(
        "homeassistant.components.http.async_get_source_ip",
        AsyncMock(return_value="127.0.0.1"),
    )
    target = Path(hass.config.path("custom_components", DOMAIN))
    await hass.async_add_executor_job(shutil.copytree, Path("custom_components") / DOMAIN, target)
    loader.async_setup(hass)
    assert await async_load_base_functionality(hass)
    async_initialize_recorder(hass)
    hass.auth = await auth_manager_from_config(hass, [], [])
    for e in config["persons"]:
        hass.states.async_set(e, "home")
    hass.states.async_set(config["alarm"], "armed_home")
    hass.states.async_set("automation.legacy", "off")
    for e in config["lights"]:
        hass.states.async_set(e, "off")
    assert await async_setup_component(
        hass, "recorder", {"recorder": {"db_url": "sqlite:///" + hass.config.path("recorder.sqlite")}}
    )
    assert await async_setup_component(
        hass, "http", {"http": {"server_port": unused_tcp_port, "server_host": "127.0.0.1"}}
    )
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_start()
    yield hass


async def create_entry(hass, config):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert flow["type"] == "form" and flow["step_id"] == "user"
    for step in ("user", "learning", "model"):
        keys = [key.schema for key in schema(config, step).schema]
        flow = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {key: config[key] for key in keys}
        )
    assert flow["type"] == "create_entry"
    await hass.async_block_till_done()
    return flow["result"]


async def test_full_setup_options_reload_and_unload(installed, config):
    hass = installed
    entry = await create_entry(hass, config)
    runtime = entry.runtime_data
    assert runtime.dry_run and not runtime.enabled
    assert hass.states.get("switch.adaptive_occupancy_simulator")
    assert hass.states.get("switch.adaptive_occupancy_simulator_dry_run").state == "on"
    assert hass.states.get("sensor.adaptive_occupancy_simulator_status").state == "disabled"
    assert hass.states.get("button.adaptive_occupancy_simulator_stop")
    second = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert second["type"] == "abort"
    options = await hass.config_entries.options.async_init(entry.entry_id)
    lighting_selector = next(
        value for key, value in options["data_schema"].schema.items() if key.schema == "lights"
    )
    assert set(lighting_selector.config["filter"][0]["domain"]) == {"light", "switch"}
    assert "switch.adaptive_occupancy_simulator" in lighting_selector.config["exclude_entities"]
    updated_lights = ["light.kitchen", "switch.table_lamp"]
    hass.states.async_set("switch.table_lamp", "off")
    for step in ("user", "learning", "model"):
        keys = [key.schema for key in schema(config, step).schema]
        data = {key: config[key] for key in keys}
        if step == "user":
            data["lights"] = updated_lights
        if step == "model":
            data["maximum_lights_on"] = 1
        options = await hass.config_entries.options.async_configure(options["flow_id"], data)
    assert options["type"] == "create_entry"
    await hass.async_block_till_done()
    assert entry.runtime_data is not runtime
    assert entry.runtime_data.config["maximum_lights_on"] == 1
    assert entry.runtime_data.config["lights"] == updated_lights
    assert entry.runtime_data.dry_run
    reloaded = entry.runtime_data
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert reloaded.closed


async def test_native_setup_with_only_lighting_switches(installed, config):
    hass = installed
    config = {**config, "lights": ["switch.table_lamp"]}
    hass.states.async_set("switch.table_lamp", "off")
    entry = await create_entry(hass, config)
    assert entry.runtime_data.config["lights"] == ["switch.table_lamp"]
    assert entry.runtime_data.dry_run and not entry.runtime_data.enabled
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("entity_id", ["light.kitchen", "switch.table_lamp"])
async def test_real_recorder_query(installed, config, entity_id):
    from functools import partial

    from homeassistant.components.recorder.history import get_significant_states
    from homeassistant.helpers.recorder import get_instance

    hass = installed
    recorder = get_instance(hass)
    await recorder.async_block_till_done()
    await hass.async_add_executor_job(recorder.block_till_done)
    start = datetime.now(UTC) - timedelta(seconds=1)
    hass.states.async_set(entity_id, "on")
    await hass.async_block_till_done()
    from homeassistant.components.recorder.tasks import CommitTask

    recorder.queue_task(CommitTask())
    await recorder.async_block_till_done()
    raw = await recorder.async_add_executor_job(
        partial(
            get_significant_states,
            hass,
            start,
            datetime.now(UTC) + timedelta(seconds=1),
            [entity_id],
            include_start_time_state=True,
            significant_changes_only=False,
            minimal_response=False,
            no_attributes=True,
        )
    )
    assert raw.get(entity_id), raw
    assert raw[entity_id][-1].state == "on"
    assert raw[entity_id][-1].last_updated.tzinfo


async def test_visual_resource_controls_and_authenticated_api(installed, config):
    import re

    from aiohttp import ClientSession
    from homeassistant.components.lovelace.const import LOVELACE_DATA
    from homeassistant.helpers import entity_registry as er

    from custom_components.adaptive_occupancy_simulator.frontend import CARD_PATH, CARD_URL
    from custom_components.adaptive_occupancy_simulator.visuals import dashboard_data

    hass = installed
    entry = await create_entry(hass, config)
    # The classic fallback must reference actual entities from a clean installation.
    classic = Path("dashboards/aos-classic.yaml").read_text()
    ids = set(
        re.findall(r"(?:button|switch|sensor|binary_sensor)\.adaptive_occupancy_simulator[a-z_]*", classic)
    )
    assert ids and all(hass.states.get(entity) for entity in ids)
    resources = hass.data[LOVELACE_DATA].resources
    assert [r["url"] for r in resources.async_items() if r["url"].startswith(CARD_PATH)] == [CARD_URL]
    registry = er.async_get(hass)
    entity = registry.async_get_entity_id("button", DOMAIN, f"{entry.entry_id}_regenerate")
    assert entity == "button.adaptive_occupancy_simulator_regenerate_preview"
    registry.async_update_entity(entity, new_entity_id="button.my_aos_new_plan")
    data = await dashboard_data(entry.runtime_data)
    assert data["controls"]["regenerate"] == "button.my_aos_new_plan"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len([r for r in resources.async_items() if r["url"].startswith(CARD_PATH)]) == 1
    url = f"http://127.0.0.1:{hass.http.server_port}"
    owner = await hass.auth.async_create_user("Test owner")
    assert owner.is_admin
    regular = await hass.auth.async_create_user("Test non-admin")
    assert not regular.is_admin
    async with ClientSession() as client:
        async with client.get(url + CARD_URL) as response:
            assert response.status == 200
            assert "javascript" in response.content_type
            assert "customElements.define" in await response.text()
        for user in (owner, regular):
            refresh = await hass.auth.async_create_refresh_token(user, client_id="http://localhost/")
            token = hass.auth.async_create_access_token(refresh)
            async with client.ws_connect(url + "/api/websocket") as ws:
                assert (await ws.receive_json())["type"] == "auth_required"
                await ws.send_json({"type": "auth", "access_token": token})
                assert (await ws.receive_json())["type"] == "auth_ok"
                await ws.send_json({"id": 1, "type": f"{DOMAIN}/dashboard"})
                result = await ws.receive_json()
                assert result["success"] == user.is_admin
                if user.is_admin:
                    assert result["result"]["controls"]["regenerate"] == "button.my_aos_new_plan"
                    assert result["result"]["history"]["frames"] == 0
                    await ws.send_json({"id": 2, "type": f"{DOMAIN}/dashboard", "day_offset": 2})
                    assert not (await ws.receive_json())["success"]
                    await ws.send_json({"id": 3, "type": f"{DOMAIN}/dashboard", "solar_shift": 121})
                    assert not (await ws.receive_json())["success"]
                # Exercise the real authenticated preferences endpoint, including
                # administrators, non-administrators and stale browser revisions.
                await ws.send_json(
                    {
                        "id": 4,
                        "type": f"{DOMAIN}/set_preferences",
                        "expected_revision": 0,
                        "light_biases": {"light.kitchen": 0.6},
                        "door_sensors": ["binary_sensor.front_door"],
                        "phone_status": {
                            "enabled": True,
                            "targets": ["notify.mobile_app_test_phone"],
                            "dashboard_path": "/dashboard-aos/activity",
                            "countdown": False,
                        },
                    }
                )
                result = await ws.receive_json()
                assert result["success"] == user.is_admin
                if user.is_admin:
                    assert result["result"]["preferences"]["revision"] == 1
                    assert not entry.runtime_data.enabled and entry.runtime_data.dry_run
                    await ws.send_json({"id": 5, "type": f"{DOMAIN}/dashboard"})
                    data = (await ws.receive_json())["result"]
                    assert data["preferences"]["light_biases"]["light.kitchen"] == 0.6
                    assert not data["plan_preferences"]["matches_current"]
                    assert data["door_activity"]["sensors"][0]["id"] == "binary_sensor.front_door"
                    assert not data["door_activity"]["logging"]
                    assert data["preferences"]["phone_status"]["targets"] == ["notify.mobile_app_test_phone"]
                    assert not data["phone_status"]["eligible"]
                    for request_id, revision, update, error in (
                        (6, 1, {"light_biases": {"light.kitchen": 1.1}}, "invalid_preferences"),
                        (7, 0, {"light_biases": {"light.kitchen": 0.0}}, "preferences_conflict"),
                        (8, 1, {"door_sensors": ["lock.front_door"]}, "invalid_preferences"),
                    ):
                        await ws.send_json(
                            {
                                "id": request_id,
                                "type": f"{DOMAIN}/set_preferences",
                                "expected_revision": revision,
                                **update,
                            }
                        )
                        result = await ws.receive_json()
                        assert not result["success"] and result["error"]["code"] == error
                    await ws.send_json(
                        {
                            "id": 9,
                            "type": f"{DOMAIN}/set_preferences",
                            "expected_revision": 1,
                            "light_biases": {"light.kitchen": 0.0},
                        }
                    )
                    result = await ws.receive_json()
                    assert result["success"]
                    assert result["result"]["preferences"]["door_sensors"] == ["binary_sensor.front_door"]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.preferences.revision == 2
    assert entry.runtime_data.preferences.light_biases == {}
    assert entry.runtime_data.preferences.door_sensors == ["binary_sensor.front_door"]
    assert entry.runtime_data.door_activity.selected == ["binary_sensor.front_door"]
    assert entry.runtime_data.preferences.phone_status["enabled"]
    assert entry.runtime_data.preferences.phone_status["targets"] == ["notify.mobile_app_test_phone"]
    assert await hass.config_entries.async_unload(entry.entry_id)
