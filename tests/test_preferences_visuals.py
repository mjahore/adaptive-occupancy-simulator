"""Exercise the shipped dashboard's preference edits, guarded saves and door journal."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

CARD_HARNESS = r"""
import {readFileSync} from 'node:fs';
import {runInThisContext} from 'node:vm';
import assert from 'node:assert/strict';
class Element {
  constructor(dataset={}) {this.dataset=dataset;this.listeners={};this.value='0';this.checked=false;this.disabled=false;this.attributes={};}
  addEventListener(type,listener) {(this.listeners[type]??=[]).push(listener);}
  setAttribute(name,value) {this.attributes[name]=value;}
  async emit(type) {for(const listener of this.listeners[type]||[])await listener({target:this});}
  closest() {return {querySelector:()=>this.output};}
}
class Root {
  constructor() {this.one={};this.many={};this.html='';}
  set innerHTML(value) {this.html=value;for(const node of new Set([...Object.values(this.one),...Object.values(this.many).flat()]))if(node)node.listeners={};}
  get innerHTML() {return this.html;}
  querySelector(selector) {return this.one[selector]||null;}
  querySelectorAll(selector) {return this.many[selector]||[];}
}
globalThis.HTMLElement=class {constructor(){this.isConnected=true;}attachShadow(){this.shadowRoot=new Root();}};
globalThis.window={customCards:[],confirm(){throw Error('Unexpected schedule replacement confirmation');}};
globalThis.customElements={get(){return false;},define(){}};
runInThisContext(readFileSync('custom_components/adaptive_occupancy_simulator/www/aos-card.js','utf8')+'\nglobalThis.Card=AOSDashboardCard;');
const copy=value=>structuredClone(value);
const start=1767225600;
const fixture={
  now:start+3600,timezone:'America/New_York',version:'0.3.0',ready:true,enabled:false,dry_run:true,status:'disabled',minimum_days:2,
  model:{best_target_days:5,mode:'baseline'},history:{frames:0,rows:[],solar:[]},controls:{},settings:{},persons:[],legacy:[],alarm:{id:'alarm_control_panel.home',name:'Home',state:'armed_home'},
  entities:[{id:'light.kitchen',name:'Kitchen & dining'},{id:'switch.hall_lamp',name:'Hall <lamp>'}],
  preferences:{revision:7,light_biases:{'light.kitchen':0,'switch.hall_lamp':0.3},door_sensors:['binary_sensor.front_door','cover.garage'],error:''},
  plan_preferences:{light_biases:{},matches_current:false},
  schedule:{kind:'saved',day:'2026-01-01',start,end:start+86400,events:0,rows:[],sunset:start+60000},
  tomorrow:{kind:'exploration',day:'2026-01-02',start:start+86400,end:start+172800,events:0,rows:[],light_biases:{},preferences_revision:6},
  door_candidates:[
    {id:'binary_sensor.front_door',name:'Front <script>door</script>',state:'off',device_class:'door'},
    {id:'binary_sensor.back_door',name:'Back door',state:'on',device_class:'opening'},
    {id:'cover.garage',name:'Garage',state:'opening',device_class:'garage'}
  ],
  door_activity:{logging:false,limit:500,error:'',sensors:[{id:'binary_sensor.front_door',name:'Front door',state:'closed'},{id:'cover.garage',name:'Garage',state:'opening'}],events:[
    {time:new Date((start+60)*1000).toISOString(),entity:'binary_sensor.front_door',state:'open',dry_run:true},
    {time:new Date((start+70)*1000).toISOString(),entity:'binary_sensor.front_door',state:'closed',dry_run:false}
  ]}
};
function makeCard(view='preferences') {
  const card=new globalThis.Card();
  card.data=copy(fixture);card.config={view};card.calls=[];
  card._hass={states:{},callWS:async message=>{card.calls.push(copy(message));if(message.type==='adaptive_occupancy_simulator/dashboard')return copy(card.data);throw Error('Unexpected write');},callService:async()=>{throw Error('Preferences and journal must never call device services');}};
  card.render();return card;
}
function output(value) {process.stdout.write(JSON.stringify(value));}
"""


def run_card(script):
    if not shutil.which("node"):
        pytest.skip("Node is needed for the isolated card interaction check")
    result = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-e", CARD_HARNESS + script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_new_tabs_preserve_all_existing_dashboard_views():
    dashboard = yaml.safe_load(Path("dashboards/aos.yaml").read_text())
    views = [view["cards"][0]["view"] for view in dashboard["views"]]
    assert views == [
        "overview",
        "activity",
        "schedule",
        "learning",
        "history",
        "model",
        "settings",
        "preferences",
        "doors",
    ]
    data = run_card(
        """
const card=makeCard('overview');
const overview=card.shadowRoot.innerHTML;
card.openView('preferences');
const preferences=card.shadowRoot.innerHTML;
card.openView('doors');
const doors=card.shadowRoot.innerHTML;
assert.equal(card.config.view,'overview');
card.openView('overview');
const restored=card.shadowRoot.innerHTML;
card.setConfig({view:'settings'});
output({overview,preferences,doors,restored,settings:card.shadowRoot.innerHTML,calls:card.calls});
"""
    )
    assert "<h1>Lighting preferences</h1>" in data["preferences"]
    assert "<h1>Door activity</h1>" in data["doors"]
    assert 'data-view="overview"' in data["doors"]
    assert "Your home, in rhythm" in data["restored"]
    for original in (data["overview"], data["settings"]):
        assert 'data-view="preferences"' in original
        assert 'data-view="doors"' in original
    assert data["calls"] == []


def test_sliders_are_relative_and_preferences_and_journal_escape_content():
    data = run_card(
        """
const card=makeCard();
card.data.preferences.error='<b>Preferences load warning</b>';
card.render();
const preferences=card.shadowRoot.innerHTML;
card.data.door_activity.error='<img src=x onerror=alert(1)> disk problem';
card.data.preferences.door_sensors.push('binary_sensor.missing');
card._hass.states['binary_sensor.missing']={state:'unavailable',attributes:{friendly_name:'Old & missing contact'}};
card.openView('doors');
output({preferences,doors:card.shadowRoot.innerHTML,oldPreview:card.previewPreferenceNote(card.data.tomorrow),currentPreview:card.previewPreferenceNote({light_biases:{'switch.hall_lamp':0.3}})});
"""
    )
    html = data["preferences"]
    assert html.count('min="-1" max="1" step="0.1"') == 2
    assert "0.0 · Learned baseline" in html
    assert "+0.3 · More likely" in html
    assert "relative preferences, not percentages" in html
    assert "observed transition matrix remain based on your actual history" in html
    assert "Current setting: +0.3 · Current plan: 0.0" in html
    assert "saved schedule uses earlier lighting preferences" in html
    assert "Kitchen &amp; dining" in html and "Hall &lt;lamp&gt;" in html
    assert "&lt;b&gt;Preferences load warning&lt;/b&gt;" in html
    assert "<b>Preferences load warning</b>" not in html
    doors = data["doors"]
    assert "&lt;script&gt;door&lt;/script&gt;" in doors
    assert "&lt;img src=x onerror=alert(1)&gt; disk problem" in doors
    assert "<script>" not in doors and "<img" not in doors
    assert "Old &amp; missing contact" in doors
    assert "Unavailable" in doors and "Opening" in doors
    assert "Dry run" in doors and "Live AOS" in doors
    assert "19:01:10" in doors  # The journal includes seconds in HA's timezone.
    assert "Up to 500 recent events are retained" in doors
    assert "preview uses earlier lighting preferences" in data["oldPreview"]
    assert data["currentPreview"] == ""


def test_input_events_never_save_or_resample_and_polling_preserves_drafts():
    data = run_card(
        """
const card=makeCard(),slider=new Element({bias:'light.kitchen'}),checkbox=new Element({doorEntity:'binary_sensor.back_door'});
slider.output=new Element();
card.shadowRoot.many['[data-bias]']=[slider];
card.shadowRoot.many['[data-door-entity]']=[checkbox];
// A generic range binding would incorrectly attach the old solar resampler.
card.shadowRoot.one['input[type=range]']=slider;
card.shadowRoot.one.output=slider.output;
card.render();
slider.value='-0.6';await slider.emit('input');await slider.emit('change');
checkbox.checked=true;await checkbox.emit('change');
assert.deepEqual(card.calls,[]);
assert.equal(card.shift,0);
assert.equal(card.lightDraft.values['light.kitchen'],-0.6);
assert.equal(slider.attributes['aria-valuetext'],'-0.6 · Less likely');
const newer=copy(card.data);newer.preferences.revision=8;newer.preferences.light_biases['light.kitchen']=0.2;
card._hass.callWS=async message=>{card.calls.push(copy(message));return newer;};
await card.refresh();
output({lightDraft:card.lightDraft,doorDraft:card.doorDraft,saved:card.data.preferences,calls:card.calls});
"""
    )
    assert data["lightDraft"]["values"]["light.kitchen"] == -0.6
    assert data["lightDraft"]["revision"] == 7
    assert "binary_sensor.back_door" in data["doorDraft"]["values"]
    assert data["doorDraft"]["revision"] == 7
    assert data["saved"]["light_biases"]["light.kitchen"] == 0.2
    assert data["calls"] == [{"type": "adaptive_occupancy_simulator/dashboard"}]


def test_explicit_field_saves_use_revision_guard_without_replacing_plan():
    data = run_card(
        """
const card=makeCard(),savedPlan=JSON.stringify(card.data.schedule);
let canonical=copy(card.data.preferences);
card.sample={events:2};
card._hass.callWS=async message=>{
  card.calls.push(copy(message));
  if(message.type==='adaptive_occupancy_simulator/dashboard')return copy(card.data);
  assert.equal(message.type,'adaptive_occupancy_simulator/set_preferences');
  assert.equal(message.expected_revision,canonical.revision);
  canonical={...canonical,revision:canonical.revision+1};
  if(message.light_biases)canonical.light_biases=copy(message.light_biases);
  if(message.door_sensors)canonical.door_sensors=copy(message.door_sensors);
  return {preferences:copy(canonical)};
};
card.editLightBias('light.kitchen',0.7);card.editDoorSelection('binary_sensor.back_door',true);
await card.action('save_light_preferences');
assert.equal(card.sample,null);
assert.equal(card.doorDraft.revision,8);
assert.equal(JSON.stringify(card.data.schedule),savedPlan);
await card.action('save_door_preferences');
assert.equal(JSON.stringify(card.data.schedule),savedPlan);
const afterSaves=copy(card.data.preferences);
await card.action('reset_light_preferences');
output({calls:card.calls,saved:afterSaves,draft:card.lightDraft,planMatches:card.data.plan_preferences.matches_current,lightMessage:card.preferenceFeedback.lights});
"""
    )
    writes = [call for call in data["calls"] if call["type"].endswith("/set_preferences")]
    assert writes == [
        {
            "type": "adaptive_occupancy_simulator/set_preferences",
            "expected_revision": 7,
            "light_biases": {"light.kitchen": 0.7, "switch.hall_lamp": 0.3},
        },
        {
            "type": "adaptive_occupancy_simulator/set_preferences",
            "expected_revision": 8,
            "door_sensors": ["binary_sensor.back_door", "binary_sensor.front_door", "cover.garage"],
        },
    ]
    assert all("resample" not in call for call in data["calls"])
    assert data["saved"]["revision"] == 9
    assert data["saved"]["light_biases"]["light.kitchen"] == 0.7
    assert data["draft"]["values"] == {"light.kitchen": 0, "switch.hall_lamp": 0}
    assert not data["planMatches"]


def test_conflict_preserves_edits_and_requires_discard_before_another_save():
    data = run_card(
        """
const card=makeCard();
card.editLightBias('light.kitchen',0.5);
const latest=copy(card.data);latest.preferences.revision=9;latest.preferences.light_biases['light.kitchen']=-0.4;
card._hass.callWS=async message=>{card.calls.push(copy(message));if(message.type.endsWith('/dashboard'))return copy(latest);throw {code:'preferences_conflict',message:'Changed elsewhere'};};
await card.action('save_light_preferences');
const preserved=copy(card.lightDraft),message=card.preferenceFeedback.lights.text,html=card.preferences();
const attempts=card.calls.length;
await card.action('save_light_preferences');
assert.equal(card.calls.length,attempts);
await card.action('discard_light_preferences');
assert.equal(card.lightDraft,null);
card.editLightBias('light.kitchen',0.2);
output({preserved,message,html,reloadedRevision:card.lightDraft.revision,saved:card.data.preferences,calls:card.calls});
"""
    )
    assert data["preserved"]["revision"] == 7
    assert data["preserved"]["values"]["light.kitchen"] == 0.5
    assert "Discard edits to reload" in data["message"]
    assert 'data-action="save_light_preferences" class="primary" disabled' in data["html"]
    assert data["reloadedRevision"] == 9
    assert data["saved"]["light_biases"]["light.kitchen"] == -0.4
    assert len([call for call in data["calls"] if call["type"].endswith("/set_preferences")]) == 1


def test_failed_save_keeps_selection_and_allows_retry():
    data = run_card(
        """
const card=makeCard('doors');
card.editDoorSelection('binary_sensor.front_door',false);card.editDoorSelection('cover.garage',false);
let fail=true;
card._hass.callWS=async message=>{card.calls.push(copy(message));if(message.type.endsWith('/dashboard'))return copy(card.data);if(fail)throw {code:'preferences_save_failed',message:'Disk <full>'};return {preferences:{...card.data.preferences,revision:8,door_sensors:[]}};};
await card.action('save_door_preferences');
const message=card.preferenceFeedback.doors.text,html=card.doors(),retained=copy(card.doorDraft);
fail=false;await card.action('save_door_preferences');
output({message,html,retained,saved:card.data.preferences,draft:card.doorDraft,calls:card.calls});
"""
    )
    assert data["retained"]["values"] == []
    assert "Your edits are still here" in data["message"]
    assert "Disk &lt;full&gt;" in data["html"]
    assert data["saved"]["door_sensors"] == []
    assert data["draft"] is None
    assert len([call for call in data["calls"] if call["type"].endswith("/set_preferences")]) == 2


def test_load_warning_allows_reviewed_defaults_to_be_saved_explicitly():
    data = run_card(
        """
const card=makeCard();
card.data.preferences={revision:0,light_biases:{'light.kitchen':0,'switch.hall_lamp':0},door_sensors:[],error:'Saved preferences could not be loaded. Baseline settings are in use.'};
card.render();const html=card.shadowRoot.innerHTML;
assert.deepEqual(card.calls,[]);
card._hass.callWS=async message=>{card.calls.push(copy(message));if(message.type.endsWith('/dashboard'))return copy(card.data);return {preferences:{...card.data.preferences,revision:1,error:''}};};
await card.action('save_light_preferences');
output({html,saved:card.data.preferences,calls:card.calls});
"""
    )
    assert "settings shown have not been saved" in data["html"]
    assert "Current setting: 0.0" in data["html"]
    assert 'data-action="save_light_preferences" class="primary" disabled' not in data["html"]
    writes = [call for call in data["calls"] if call["type"].endswith("/set_preferences")]
    assert writes == [
        {
            "type": "adaptive_occupancy_simulator/set_preferences",
            "expected_revision": 0,
            "light_biases": {"light.kitchen": 0, "switch.hall_lamp": 0},
        }
    ]
    assert data["saved"]["error"] == ""


def test_older_dashboard_responses_cannot_replace_newly_saved_preferences():
    data = run_card(
        """
const card=makeCard(),old=copy(card.data);
card.editLightBias('light.kitchen',0.8);
let completeOld,reads=0;
card._hass.callWS=async message=>{
  card.calls.push(copy(message));
  if(message.type.endsWith('/set_preferences'))return {preferences:{...old.preferences,revision:8,light_biases:copy(message.light_biases)}};
  if(++reads===1)return new Promise(resolve=>{completeOld=resolve;});
  return copy(card.data);
};
const pending=card.refresh();
await card.action('save_light_preferences');
completeOld(copy(old));await pending;
output({saved:card.data.preferences,draft:card.lightDraft,loading:card.loading,matches:card.data.plan_preferences.matches_current});
"""
    )
    assert data["saved"]["revision"] == 8
    assert data["saved"]["light_biases"]["light.kitchen"] == 0.8
    assert data["draft"] is None and not data["loading"]
    assert not data["matches"]


def test_authoritative_revision_rollback_is_visible_and_discard_can_recover():
    data = run_card(
        """
const card=makeCard();
card.editLightBias('light.kitchen',0.6);
const reset=copy(card.data);
reset.preferences={revision:0,light_biases:{'light.kitchen':0,'switch.hall_lamp':0},door_sensors:[],error:'Saved preferences could not be loaded. Baseline settings are in use.'};
card._hass.callWS=async message=>{card.calls.push(copy(message));if(message.type.endsWith('/dashboard'))return copy(reset);throw {code:'preferences_conflict',message:'Revision changed after restore'};};
await card.refresh();
assert.equal(card.data.preferences.revision,0);
assert.equal(card.lightDraft.revision,7);
await card.action('save_light_preferences');
const warning=card.shadowRoot.innerHTML;
await card.action('discard_light_preferences');
card.editLightBias('light.kitchen',0.2);
output({warning,draft:card.lightDraft,saved:card.data.preferences});
"""
    )
    assert "Saved preferences could not be loaded" in data["warning"]
    assert "Discard edits to reload" in data["warning"]
    assert data["draft"]["revision"] == 0
    assert data["draft"]["values"]["light.kitchen"] == 0.2
    assert data["saved"]["revision"] == 0


def test_door_journal_pages_retained_history_while_disabled_and_search_is_local():
    data = run_card(
        """
const card=makeCard('doors');
card.data.door_activity.events=Array.from({length:55},(_,i)=>({time:new Date((start+i)*1000).toISOString(),entity:'binary_sensor.front_door',state:i%2?'open':'closed',dry_run:true}));
const original=JSON.stringify(card.data.door_activity.events),first=card.doors();
card.doorPage=1;const second=card.doors();
card.doorSearch='back';const options=card.doorOptions();
assert.equal(JSON.stringify(card.data.door_activity.events),original);
output({first,second,options,calls:card.calls});
"""
    )
    assert "1–50 of 55 retained events" in data["first"]
    assert "51–55 of 55 retained events" in data["second"]
    assert "Paused · AOS is disabled" in data["first"]
    assert "Back door" in data["options"] and "Garage" not in data["options"]
    assert data["calls"] == []
