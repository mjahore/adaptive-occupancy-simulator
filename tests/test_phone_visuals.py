"""Phone setup stays opt-in and its UI describes requests without claiming delivery."""

from test_preferences_visuals import run_card

PHONE_SETUP = r"""
fixture.preferences.phone_status={enabled:false,targets:[],dashboard_path:'/lovelace',countdown:false};
fixture.preferences.phone_error='';
fixture.phone_candidates=[
  {id:'notify.mobile_app_phone_one',name:'Phone one',available:true},
  {id:'notify.mobile_app_phone_two',name:'Phone two',available:true},
  {id:'notify.mobile_app_phone_three',name:'Phone three',available:true},
  {id:'notify.mobile_app_phone_four',name:'Phone four',available:true},
  {id:'notify.mobile_app_phone_five',name:'Phone five',available:true}
];
fixture.phone_status={enabled:false,eligible:false,status:'disabled',preview:{title:'AOS · Disabled',message:'AOS is disabled. Kitchen & dining is reported on.',next_action:null,reported_on:1,unknown:0,timezone:fixture.timezone,dry_run:false},window:null,next_window:{start:start+600,end:start+7200},targets:[],daily_limit:100,error:'',next_update:null};
"""


def run_phone(script):
    return run_card(PHONE_SETUP + script)


def test_phone_view_is_reachable_from_existing_dashboard_and_preview_is_read_only():
    data = run_phone(
        r"""
const card=makeCard('overview'),overview=card.shadowRoot.innerHTML;
card.openView('phone');const phone=card.shadowRoot.innerHTML;
assert.equal(card.config.view,'overview');
await card.refresh();
card.setConfig({view:'settings'});const settings=card.shadowRoot.innerHTML;
card.setConfig({view:'phone'});assert.match(card.shadowRoot.innerHTML,/<h1>Phone status<\/h1>/);
output({overview,phone,settings,calls:card.calls,settingsSaved:card.data.preferences.phone_status});
"""
    )
    assert 'data-view="phone"' in data["overview"]
    assert 'data-view="phone"' in data["settings"]
    phone = data["phone"]
    assert "Phone status is off" in phone
    assert "read-only preview" in phone
    assert "without sending a phone request" in phone
    assert "iOS 17.2+ or Android 16+" in phone
    assert "initial notification may alert" in phone
    assert "timer can replace the status text" in phone
    assert "DASHBOARDS.md#phone-status" in phone
    assert "checked" not in phone.split('data-phone-field="enabled"')[1].split(">")[0]
    assert "checked" not in phone.split('data-phone-field="countdown"')[1].split(">")[0]
    assert data["settingsSaved"] == {
        "enabled": False,
        "targets": [],
        "dashboard_path": "/lovelace",
        "countdown": False,
    }
    assert data["calls"] == [{"type": "adaptive_occupancy_simulator/dashboard"}]


def test_phone_form_events_make_drafts_and_refresh_preserves_all_three_editors():
    data = run_phone(
        """
const card=makeCard('phone'),enabled=new Element({phoneField:'enabled'}),path=new Element({phoneField:'dashboard_path'}),countdown=new Element({phoneField:'countdown'}),target=new Element({phoneTarget:'notify.mobile_app_phone_one'});
card.shadowRoot.many['[data-phone-field]']=[enabled,path,countdown];
card.shadowRoot.many['[data-phone-target]']=[target];
card.render();
enabled.checked=true;await enabled.emit('change');
assert.equal(card.preferenceCanSave('phone'),false);
target.checked=true;await target.emit('change');
path.value='/dashboard-aos/overview';await path.emit('input');
countdown.checked=true;await countdown.emit('change');
card.editLightBias('light.kitchen',0.6);card.editDoorSelection('binary_sensor.back_door',true);
assert.deepEqual(card.calls,[]);
assert.equal(card.data.preferences.phone_status.enabled,false);
const fresh=copy(card.data);fresh.preferences.revision=8;
card._hass.callWS=async message=>{card.calls.push(copy(message));return fresh;};
await card.refresh();
output({phone:card.phoneDraft,light:card.lightDraft,door:card.doorDraft,saved:card.data.preferences,calls:card.calls});
"""
    )
    assert data["phone"]["revision"] == 7
    assert data["phone"]["values"] == {
        "enabled": True,
        "targets": ["notify.mobile_app_phone_one"],
        "dashboard_path": "/dashboard-aos/overview",
        "countdown": True,
    }
    assert data["light"]["revision"] == 7
    assert data["light"]["values"]["light.kitchen"] == 0.6
    assert data["door"]["revision"] == 7
    assert "binary_sensor.back_door" in data["door"]["values"]
    assert not data["saved"]["phone_status"]["enabled"]
    assert data["calls"] == [{"type": "adaptive_occupancy_simulator/dashboard"}]


def test_phone_saves_are_field_only_and_advance_other_local_drafts_without_clobbering():
    data = run_phone(
        """
const card=makeCard('phone'),savedPlan=JSON.stringify(card.data.schedule);
let canonical=copy(card.data.preferences);
card.sample={events:4};
card._hass.callWS=async message=>{
  card.calls.push(copy(message));
  if(message.type.endsWith('/dashboard'))return copy(card.data);
  assert.equal(message.type,'adaptive_occupancy_simulator/set_preferences');
  assert.equal(message.expected_revision,canonical.revision);
  canonical={...canonical,revision:canonical.revision+1};
  for(const field of ['light_biases','door_sensors','phone_status'])if(field in message)canonical[field]=copy(message[field]);
  return {preferences:copy(canonical)};
};
card.editPhoneTarget('notify.mobile_app_phone_two',true);card.editPhoneField('enabled',true);card.editPhoneField('dashboard_path','/aos-dashboard/overview');
card.editLightBias('light.kitchen',0.4);card.editDoorSelection('binary_sensor.back_door',true);
await card.action('save_phone_preferences');
assert.equal(card.lightDraft.revision,8);assert.equal(card.doorDraft.revision,8);
assert.equal(card.sample.events,4);
await card.action('save_light_preferences');
assert.equal(card.doorDraft.revision,9);
card.editPhoneField('countdown',true);
await card.action('save_door_preferences');
assert.equal(card.phoneDraft.revision,10);
assert.equal(card.phoneDraft.values.countdown,true);
await card.action('save_phone_preferences');
assert.equal(JSON.stringify(card.data.schedule),savedPlan);
output({calls:card.calls,saved:card.data.preferences,drafts:[card.lightDraft,card.doorDraft,card.phoneDraft]});
"""
    )
    writes = [call for call in data["calls"] if call["type"].endswith("/set_preferences")]
    assert [call["expected_revision"] for call in writes] == [7, 8, 9, 10]
    assert set(writes[0]) == {"type", "expected_revision", "phone_status"}
    assert writes[0]["phone_status"] == {
        "enabled": True,
        "targets": ["notify.mobile_app_phone_two"],
        "dashboard_path": "/aos-dashboard/overview",
        "countdown": False,
    }
    assert set(writes[1]) == {"type", "expected_revision", "light_biases"}
    assert set(writes[2]) == {"type", "expected_revision", "door_sensors"}
    assert writes[3]["phone_status"]["countdown"]
    assert data["saved"]["light_biases"]["light.kitchen"] == 0.4
    assert "binary_sensor.back_door" in data["saved"]["door_sensors"]
    assert data["drafts"] == [None, None, None]
    assert all("resample" not in call for call in data["calls"])


def test_dashboard_path_helper_edits_only_the_draft_and_invalid_paths_cannot_save():
    data = run_phone(
        r"""
const card=makeCard('phone');
window.location={pathname:'/dashboard-aos/overview',search:'?edit=1',hash:'#tab'};
await card.action('phone_use_dashboard');
const copied=card.phoneDraft.values.dashboard_path;
assert.equal(card.data.preferences.phone_status.dashboard_path,'/lovelace');
const invalid=['https://example.com/aos','//example.com','/aos?edit=1','/aos#tab','/aos%2f','/a:b','/a\b','/bad path','/π','/'+('a'.repeat(256))];
invalid.push('/_private','/-dashboard','/aos'+String.fromCharCode(10),'/a'+String.fromCharCode(92)+'b');
for(const path of invalid){card.editPhoneField('dashboard_path',path);assert.ok(card.phoneValidation());await card.action('save_phone_preferences');}
card.editPhoneField('dashboard_path','/aos-dashboard/overview');
assert.equal(card.phoneValidation(),'');
card.editPhoneField('dashboard_path','/');assert.equal(card.phoneValidation(),'');
output({copied,calls:card.calls});
"""
    )
    assert data["copied"] == "/dashboard-aos/overview"
    assert data["calls"] == []


def test_phone_selection_is_bounded_and_missing_selected_services_are_removable():
    data = run_phone(
        """
const card=makeCard('phone');
card.editPhoneField('enabled',true);
assert.match(card.phoneValidation(),/Select at least one phone/);
for(const target of card.data.phone_candidates)card.editPhoneTarget(target.id,true);
assert.equal(card.phoneDraft.values.targets.length,4);
assert.equal(card.phoneValidation(),'');
const options=card.phoneOptions();
const missing=makeCard('phone');
missing.data.preferences.phone_status.targets=['notify.mobile_app_retired_phone'];
const retained=missing.phoneOptions();
missing.editPhoneTarget('notify.mobile_app_retired_phone',false);
output({options,retained,selected:card.phoneDraft.values.targets,removed:missing.phoneDraft.values.targets,calls:[...card.calls,...missing.calls]});
"""
    )
    assert len(data["selected"]) == 4
    assert (
        "disabled"
        in data["options"].split('data-phone-target="notify.mobile_app_phone_five"')[1].split(">")[0]
    )
    assert "notify.mobile_app_retired_phone" in data["retained"]
    assert "Service unavailable" in data["retained"]
    assert data["removed"] == []
    assert data["calls"] == []


def test_phone_conflict_preserves_drafts_and_discard_only_resets_phone_editor():
    data = run_phone(
        """
const card=makeCard('phone');
card.editLightBias('light.kitchen',0.8);card.editDoorSelection('binary_sensor.back_door',true);
card.editPhoneTarget('notify.mobile_app_phone_one',true);card.editPhoneField('enabled',true);
const fresh=copy(card.data);fresh.preferences.revision=10;fresh.preferences.phone_status.targets=['notify.mobile_app_phone_two'];
card._hass.callWS=async message=>{card.calls.push(copy(message));if(message.type.endsWith('/dashboard'))return copy(fresh);throw {code:'preferences_conflict',message:'Settings changed elsewhere'};};
await card.action('save_phone_preferences');
const preserved=copy(card.phoneDraft),message=card.preferenceFeedback.phone.text;
const before=card.calls.length;await card.action('save_phone_preferences');assert.equal(card.calls.length,before);
await card.action('discard_phone_preferences');assert.equal(card.phoneDraft,null);
card.editPhoneField('enabled',true);
output({preserved,message,phone:card.phoneDraft,light:card.lightDraft,door:card.doorDraft,calls:card.calls});
"""
    )
    assert data["preserved"]["values"]["targets"] == ["notify.mobile_app_phone_one"]
    assert "Discard edits to reload" in data["message"]
    assert data["phone"]["revision"] == 10
    assert data["phone"]["values"]["targets"] == ["notify.mobile_app_phone_two"]
    assert data["light"]["values"]["light.kitchen"] == 0.8
    assert "binary_sensor.back_door" in data["door"]["values"]
    assert len([call for call in data["calls"] if call["type"].endswith("/set_preferences")]) == 1


def test_malformed_saved_phone_defaults_can_be_reviewed_and_saved_without_other_changes():
    data = run_phone(
        """
const card=makeCard('phone');
card.data.preferences.phone_error='<b>Invalid saved phone settings</b>';
card.render();const html=card.shadowRoot.innerHTML;
assert.equal(card.preferenceCanSave('phone'),true);
assert.equal(card.preferenceCanSave('lights'),false);
assert.equal(card.preferenceCanSave('doors'),false);
const other={light_biases:copy(card.data.preferences.light_biases),door_sensors:copy(card.data.preferences.door_sensors)};
card._hass.callWS=async message=>{card.calls.push(copy(message));if(message.type.endsWith('/dashboard'))return copy(card.data);return {preferences:{...card.data.preferences,revision:8,phone_error:''}};};
await card.action('save_phone_preferences');
assert.deepEqual(card.data.preferences.light_biases,other.light_biases);assert.deepEqual(card.data.preferences.door_sensors,other.door_sensors);
output({html,calls:card.calls,saved:card.data.preferences});
"""
    )
    assert "&lt;b&gt;Invalid saved phone settings&lt;/b&gt;" in data["html"]
    assert "settings shown have not been saved" in data["html"]
    writes = [call for call in data["calls"] if call["type"].endswith("/set_preferences")]
    assert writes == [
        {
            "type": "adaptive_occupancy_simulator/set_preferences",
            "expected_revision": 7,
            "phone_status": {
                "enabled": False,
                "targets": [],
                "dashboard_path": "/lovelace",
                "countdown": False,
            },
        }
    ]
    assert data["saved"]["phone_error"] == ""


def test_phone_preview_and_request_diagnostics_escape_content_and_do_not_claim_acknowledgement():
    data = run_phone(
        """
const card=makeCard('phone');
card.data.phone_status={enabled:true,eligible:true,status:'active',preview:{title:'AOS <img src=x>',message:'Paused <script>error</script>',next_action:{time:start+1200,entity:'light.kitchen',name:'Kitchen & dining',on:true,planned:true},reported_on:2,unknown:1,timezone:fixture.timezone,dry_run:true},window:{start:start-600,end:start+7200},next_window:null,daily_limit:100,error:'Storage <failed>',next_update:new Date((start+180)*1000).toISOString(),targets:[{id:'notify.mobile_app_phone_one',name:'Phone <one>',available:true,active:true,requests_today:3,last_request:new Date((start+120)*1000).toISOString(),last_completed:new Date((start+60)*1000).toISOString(),error:'Service <unavailable>',cooldown_until:new Date((start+600)*1000).toISOString()}]};
card.render();output({html:card.shadowRoot.innerHTML,calls:card.calls});
"""
    )
    html = data["html"]
    assert "Lighting window active" in html
    assert "2 reported on · 1 unknown" in html
    assert "Next planned action: Kitchen &amp; dining on" in html
    assert "Last service completion" in html
    assert "does not confirm that a phone received or displayed the update" in html
    assert "19:02:00" in html and "19:01:00" in html
    assert "Cooldown until" in html and "19:10:00" in html
    assert "3 / 100" in html and "midnight UTC" in html
    assert "&lt;img src=x&gt;" in html and "&lt;script&gt;error&lt;/script&gt;" in html
    assert "Phone &lt;one&gt;" in html and "Service &lt;unavailable&gt;" in html
    assert "Storage &lt;failed&gt;" in html
    assert "<script>" not in html and "<img" not in html
    assert data["calls"] == []


def test_pre_save_dashboard_response_cannot_restore_disabled_phone_preferences():
    data = run_phone(
        """
const card=makeCard('phone'),old=copy(card.data);
card.editPhoneTarget('notify.mobile_app_phone_one',true);card.editPhoneField('enabled',true);
let finishOld,reads=0;
card._hass.callWS=async message=>{
  card.calls.push(copy(message));
  if(message.type.endsWith('/set_preferences'))return {preferences:{...old.preferences,revision:8,phone_status:copy(message.phone_status)}};
  if(++reads===1)return new Promise(resolve=>{finishOld=resolve;});
  return copy(card.data);
};
const pending=card.refresh();await card.action('save_phone_preferences');finishOld(copy(old));await pending;
output({saved:card.data.preferences,draft:card.phoneDraft,loading:card.loading,calls:card.calls});
"""
    )
    assert data["saved"]["revision"] == 8
    assert data["saved"]["phone_status"]["enabled"]
    assert data["saved"]["phone_status"]["targets"] == ["notify.mobile_app_phone_one"]
    assert data["draft"] is None and not data["loading"]


def test_older_dashboard_response_without_phone_api_has_a_clear_upgrade_message():
    data = run_phone(
        """
const card=makeCard('phone');delete card.data.phone_status;delete card.data.preferences.phone_status;card.render();
output({html:card.shadowRoot.innerHTML,calls:card.calls});
"""
    )
    assert "Update and restart AOS" in data["html"]
    assert data["calls"] == []
