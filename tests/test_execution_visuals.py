"""Execution visibility must be live, bounded and truthful about reported states."""

import json
import shutil
import subprocess
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.adaptive_occupancy_simulator.diagnostics import async_get_config_entry_diagnostics
from custom_components.adaptive_occupancy_simulator.sensor import AOSSensor
from custom_components.adaptive_occupancy_simulator.visuals import dashboard_data


def execution_snapshot():
    return {
        "counters": {"attempts": 3, "confirmed": 1, "retries": 1, "failures": 1, "recovered": 0},
        "devices": {
            "light.kitchen": {
                "desired": True,
                "reported": "off",
                "status": "cooldown",
                "attempt": 3,
                "cooldown_until": 1800000000,
                "last_error": "Private device details: no response",
                "confirmed_at": None,
            }
        },
        "pending": 0,
        "cooldowns": 1,
        "mismatches": 1,
    }


async def test_execution_status_is_live_despite_cached_historical_charts(runtime):
    report = execution_snapshot()
    runtime.execution_diagnostics = lambda: deepcopy(report)
    first = await dashboard_data(runtime)
    historical_cache = runtime.visual_cache
    report["devices"]["light.kitchen"].update(status="confirmed", reported="on", last_error="")
    report.update(mismatches=0, cooldowns=0)
    report["counters"]["confirmed"] += 1
    second = await dashboard_data(runtime)
    assert runtime.visual_cache is historical_cache
    assert first["execution"]["mismatches"] == 1
    assert second["execution"]["mismatches"] == 0
    assert second["execution"]["devices"]["light.kitchen"]["reported"] == "on"
    assert second["execution"]["counters"]["confirmed"] == 2


async def test_native_execution_summary_and_diagnostic_export_omit_device_details(runtime, hass):
    report = execution_snapshot()
    runtime.execution_diagnostics = lambda: deepcopy(report)
    sensor = AOSSensor(runtime, "activity", "Activity")
    native = sensor.extra_state_attributes["execution"]
    assert native["counters"] == report["counters"]
    assert native["cooldowns"] == 1
    assert "devices" not in native
    diagnostic = await async_get_config_entry_diagnostics(hass, SimpleNamespace(runtime_data=runtime))
    assert diagnostic["execution"] == native
    serialized = json.dumps(diagnostic)
    assert "light.kitchen" not in serialized
    assert "Private device details" not in serialized


async def test_frontend_updates_old_version_resource_in_place(hass, monkeypatch):
    """A release URL replaces the stale module without duplicating the resource."""
    from homeassistant.components.lovelace.const import LOVELACE_DATA
    from homeassistant.components.lovelace.resources import ResourceStorageCollection

    from custom_components.adaptive_occupancy_simulator import frontend

    resources = ResourceStorageCollection(hass, SimpleNamespace(async_load=AsyncMock(return_value={})))
    old = await resources.async_create_item({"url": f"{frontend.CARD_PATH}?v=0.1.9", "res_type": "module"})
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=resources)
    monkeypatch.setattr(hass, "http", SimpleNamespace(async_register_static_paths=AsyncMock()))
    monkeypatch.setattr(frontend.websocket_api, "async_register_command", Mock())
    await frontend.async_setup_frontend(hass)
    await frontend.async_setup_frontend(hass)
    assert list(resources.async_items()) == [{"id": old["id"], "url": frontend.CARD_URL, "type": "module"}]


@pytest.mark.skipif(not shutil.which("node"), reason="Node is needed for the isolated card render check")
def test_activity_keeps_error_details_and_timeline_marks_only_reported_confirmations():
    script = r"""
import {readFileSync} from 'node:fs';
import {runInThisContext} from 'node:vm';
globalThis.HTMLElement=class {attachShadow(){this.shadowRoot={};}};
globalThis.window={customCards:[]};
globalThis.customElements={get(){return false;},define(){}};
runInThisContext(readFileSync('custom_components/adaptive_occupancy_simulator/www/aos-card.js','utf8')+'\nglobalThis.Card=AOSDashboardCard;');
const card=new globalThis.Card(),start=1767225600,now=start+3600;
const event=(result,action,offset=0,entity='light.kitchen')=>({result,action,entity,time:new Date((now-600+offset)*1000).toISOString(),source:'bootstrap',detail:'<img src=x onerror=alert(1)> no response'});
card.data={now,timezone:'UTC',entities:[{id:'light.kitchen',name:'Kitchen & dining'}],ready:true,overrides:{},activity:[event('confirmed','on'),event('confirmed','off',60),event('called','on'),event('confirmed','on',0,'light.other'),event('confirmed','on',86400)],execution:{counters:{attempts:3,confirmed:2,retries:1,failures:1,recovered:1},pending:0,cooldowns:1,mismatches:1,devices:{'light.kitchen':{desired:true,reported:'off',status:'cooldown',attempt:3,cooldown_until:now+60,last_error:'<script>private error</script>',confirmed_at:now-600}}}};
card.fullDay=true;
const plan={day:'2026-01-01',start,end:start+86400,events:2,kind:'saved',rows:[{entity:'light.kitchen',intervals:[{start:start+1200,end:start+1800,source:'bootstrap'}]}]};
const rendered={activity:card.activity(),saved:card.timeline(plan),preview:card.timeline({...plan,kind:'exploration'})};
card.data.execution.devices['light.kitchen'].desired=null;
card.data.execution.devices['light.kitchen'].status='stopped';
card.data.execution.mismatches=0;
rendered.stopped=card.executionHealth();
rendered.stoppedCompact=card.executionHealth(true);
process.stdout.write(JSON.stringify(rendered));
"""
    result = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-e", script],
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads(result.stdout)
    assert "no response" in data["activity"]
    assert "&lt;img src=x onerror=alert(1)&gt;" in data["activity"]
    assert "&lt;script&gt;private error&lt;/script&gt;" in data["activity"]
    assert "<script>" not in data["activity"] and "<img" not in data["activity"]
    assert "Kitchen &amp; dining" in data["activity"]
    assert "Cooldown until" in data["activity"]
    assert "Report" in data["activity"] and "requested state was reported" in data["activity"]
    assert data["saved"].count("<circle ") == 2
    assert "Home Assistant reported on" in data["saved"]
    assert "Home Assistant reported off" in data["saved"]
    assert "not continuous measured on periods" in data["saved"]
    assert "<circle " not in data["preview"]
    for stopped in (data["stopped"], data["stoppedCompact"]):
        assert "No active target / off" in stopped
        assert "stopped" in stopped
        assert "Cooldown until" in stopped
        assert "Retry after" not in stopped
        assert "0 requested/reported mismatches" in stopped
