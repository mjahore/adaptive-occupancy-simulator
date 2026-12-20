/* AOS visual dashboard. No remote assets, dependencies, or device calls from previews. */
const escapeHTML = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct = (v) => v == null ? '—' : `${Math.round(v * 100)}%`;
const label = (v) => String(v || '').replaceAll('_', ' ');
const views = ['overview', 'activity', 'schedule', 'learning', 'history', 'model', 'settings', 'preferences', 'doors', 'phone'];
const preferenceEditors = {lights:{draft:'lightDraft',suffix:'light'},doors:{draft:'doorDraft',suffix:'door'},phone:{draft:'phoneDraft',suffix:'phone'}};
const styles = `
:host{display:block;color:var(--primary-text-color,#202124);font-family:var(--paper-font-body1_-_font-family,system-ui,sans-serif)}
*{box-sizing:border-box}main{max-width:1120px;margin:0 auto;padding:12px 12px 36px}header{display:flex;align-items:center;justify-content:space-between;gap:16px;margin:8px 0 24px}h1{font-size:26px;letter-spacing:-.7px;margin:0 0 5px}h2{font-size:18px;margin:0;font-weight:650}h3{font-size:14px;margin:0 0 12px}p{line-height:1.55;margin:12px 0 0}.muted,.note{color:var(--secondary-text-color,#73777d);font-size:12px;line-height:1.6}.note{margin-top:16px}.eyebrow{font-size:11px;text-transform:uppercase;letter-spacing:1.5px;color:var(--secondary-text-color,#73777d);margin-bottom:8px}
.card{background:var(--ha-card-background,var(--card-background-color,#fff));border:1px solid var(--divider-color,#e6e8eb);border-radius:18px;padding:24px;margin-bottom:18px;box-shadow:0 2px 5px #00000003}.heading,.tools{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}.heading{margin-bottom:20px}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:18px}.two{display:grid;grid-template-columns:1fr 1fr;gap:18px}.two>.card{margin:0 0 18px}.metric{font-size:27px;font-weight:650;letter-spacing:-.5px;line-height:1.5}.metric small{font-size:14px;font-weight:400;color:var(--secondary-text-color,#73777d)}.pill{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:20px;font-size:12px;background:#5a94df16;color:var(--primary-text-color,#202124)}.dot{width:7px;height:7px;border-radius:50%;background:#5a94df}.gold .dot{background:#dba53a}.warn{background:#dfa43118;padding:12px 16px;border-radius:10px;line-height:1.6;margin-bottom:16px}.error{background:#d24a4a16;padding:12px;border-radius:10px;white-space:pre-wrap}
button,select{font:inherit;font-size:13px;color:inherit;background:var(--ha-card-background,var(--card-background-color,#fff));border:1px solid var(--divider-color,#ddd);border-radius:20px;padding:8px 14px;cursor:pointer}button:hover{background:#7b8ca314}button:disabled{opacity:.45;cursor:default}button.primary{background:#dba53a;color:#241a04;border-color:#dba53a}button.selected{background:#5a94df16;border-color:#5a94df;color:var(--primary-text-color,#202124)}.toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}a{color:var(--primary-color,#4084cb)}.scroll{overflow-x:auto;max-width:100%;overscroll-behavior-x:contain}svg{display:block;width:100%;height:auto;min-width:650px}.chart text{fill:var(--primary-text-color,#202124);font-size:14px}.chart .small{fill:var(--secondary-text-color,#777);font-size:12px}.track{fill:var(--secondary-background-color,#f3f4f6)}.line{stroke:var(--divider-color,#e7e8eb);stroke-width:1}.bar{fill:#dba53a}.past{opacity:.5}.axis{font-size:12px}.empty{padding:35px 15px;text-align:center;border-radius:12px;background:var(--secondary-background-color,#f6f7f8);color:var(--secondary-text-color,#73777d);line-height:1.6}.slider{display:flex;align-items:center;gap:16px;margin:20px 0}.slider input{width:100%;accent-color:#dba53a;cursor:pointer}.slider output{min-width:100px;text-align:right;font-size:13px}.progress{height:6px;border-radius:8px;background:var(--secondary-background-color,#f1f2f3);margin:12px 0}.progress span{display:block;height:100%;border-radius:8px;background:#dba53a}.legend{display:flex;gap:20px;flex-wrap:wrap;margin-top:12px;font-size:12px;color:var(--secondary-text-color,#73777d)}.swatch{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}.table{width:100%;border-collapse:collapse;font-size:13px}.table th,.table td{text-align:left;padding:11px 8px;border-bottom:1px solid var(--divider-color,#eee);vertical-align:top;overflow-wrap:anywhere}.table th{font-size:11px;font-weight:500;color:var(--secondary-text-color,#777);text-transform:uppercase;letter-spacing:.7px}.table td small{color:var(--secondary-text-color,#777)}.coverage{display:flex;gap:3px;align-items:flex-end;height:64px;margin:20px 0 8px}.coverage span{flex:1;min-width:3px;border-radius:3px 3px 0 0;background:#dba53a}.coverage .gap{background:var(--divider-color,#eee)}.solar-row{display:grid;grid-template-columns:145px 1fr 155px;gap:12px;align-items:center;margin:20px 0;font-size:13px}.solar-track{height:9px;background:var(--secondary-background-color,#f1f2f3);border-radius:5px;position:relative}.solar-fill{position:absolute;height:9px;background:#5895e2;border-radius:5px}.solar-ci{position:absolute;top:-4px;height:17px;border-left:2px solid var(--primary-text-color,#333);border-right:2px solid var(--primary-text-color,#333);border-top:1px solid var(--primary-text-color,#333);opacity:.6}.solar-zero{position:absolute;left:50%;top:-3px;height:15px;border-left:1px solid var(--secondary-text-color,#999)}.right{text-align:right}.tight{margin:0}.subtle{padding:0;border:0;background:transparent}.footer{font-size:11px;color:var(--secondary-text-color,#888);text-align:center;margin-top:24px}
.feature-nav{margin:-4px 0 20px}.preference-row{padding:20px 0;border-bottom:1px solid var(--divider-color,#eee)}.preference-row:first-child{padding-top:8px}.preference-row .slider{margin:16px 0 6px}.preference-row input[type=range]{min-height:32px}.preference-row output{min-width:165px}.bias-scale{display:flex;justify-content:space-between;gap:12px;font-size:11px;color:var(--secondary-text-color,#73777d);padding-right:181px}.preference-actions{margin-top:20px}.door-search{display:block;width:100%;margin:20px 0 12px;padding:12px;border:1px solid var(--divider-color,#ddd);border-radius:10px;color:inherit;background:var(--ha-card-background,var(--card-background-color,#fff));font:inherit}.door-options{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;max-height:360px;overflow-y:auto}.door-option{display:flex;align-items:flex-start;gap:10px;padding:12px;border:1px solid var(--divider-color,#eee);border-radius:10px;cursor:pointer;overflow-wrap:anywhere}.door-option input{margin-top:4px;accent-color:#dba53a}.door-option small{display:block;font-size:11px;color:var(--secondary-text-color,#73777d);margin-top:4px}.door-option strong{font-size:13px}.journal-footer{margin-top:16px}.status-line{min-height:20px}
.phone-toggle{display:flex;align-items:flex-start;gap:10px;cursor:pointer;margin:18px 0}.phone-toggle input{margin-top:5px;accent-color:#dba53a}.phone-toggle small{display:block;color:var(--secondary-text-color,#73777d);font-size:12px;line-height:1.6;margin-top:5px}.phone-field{margin-top:22px}.phone-path{display:block;width:100%;margin:8px 0;padding:12px;border:1px solid var(--divider-color,#ddd);border-radius:10px;color:inherit;background:var(--ha-card-background,var(--card-background-color,#fff));font:inherit}.phone-preview{padding:18px 20px;border:1px solid var(--divider-color,#ddd);border-radius:16px;background:var(--secondary-background-color,#f6f7f8);overflow-wrap:anywhere}.phone-preview h3{font-size:16px;margin:6px 0}.phone-preview p{white-space:pre-wrap;margin:6px 0}.phone-windows{display:flex;flex-wrap:wrap;gap:12px 24px;margin-top:16px}.phone-windows div{font-size:13px}.phone-windows small{display:block;color:var(--secondary-text-color,#73777d);font-size:11px;margin-bottom:3px}
@media(max-width:650px){main{padding:5px 4px 24px}.card{padding:18px 14px;border-radius:14px}.grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.two{grid-template-columns:1fr;gap:0}h1{font-size:23px}.heading{gap:12px;margin-bottom:16px}.solar-row{grid-template-columns:95px 1fr 88px;font-size:11px;gap:8px}.metric{font-size:24px}.slider{gap:8px}.toolbar{gap:6px}button,select{padding:8px 11px}header{margin-bottom:18px}.chart-label{max-width:90px}.preference-row .slider{flex-wrap:wrap}.preference-row output{width:100%;text-align:left}.bias-scale{padding-right:0}.door-options{grid-template-columns:1fr}}
`;
class AOSDashboardCard extends HTMLElement {
  constructor() {super(); this.attachShadow({mode:'open'}); this.group='all'; this.fullDay=false; this.shift=0; this.offset=0; this.request=0; this.preferenceFeedback={}; this.preferenceConflicts={}; this.doorSearch=''; this.doorPage=0;}
  setConfig(config) {if (!views.includes(config.view || 'overview')) throw Error('Choose an AOS dashboard view'); if(this.config && this.config.view!==config.view)this.localView=null; this.config=config; this.render();}
  set hass(value) {const first=!this._hass; this._hass=value; if(first && this.isConnected) this.refresh();}
  connectedCallback() {this.timer=setInterval(()=>{if(!this.acting&&!this.shadowRoot.activeElement?.matches('[data-bias], [data-door-search], [data-door-entity], [data-phone-field], [data-phone-target]'))this.refresh();},30000); if(this._hass) this.refresh();}
  disconnectedCallback() {clearInterval(this.timer); this.request++; this.loading=false;}
  getCardSize() {return 18;}
  getGridOptions() {return {columns:36,min_columns:12,rows:'auto'};}
  static getStubConfig() {return {view:'overview'};}
  name(id) {return this._hass?.states?.[id]?.attributes?.friendly_name || this.data?.entities?.find(e=>e.id===id)?.name || this.data?.door_candidates?.find(e=>e.id===id)?.name || this.data?.door_activity?.sensors?.find(e=>e.id===id)?.name || id;}
  clock(ts,seconds=false) {return ts == null ? '—' : new Intl.DateTimeFormat(this._hass?.locale?.language || 'en', {hour:'2-digit',minute:'2-digit',...(seconds?{second:'2-digit'}:{}),hourCycle:'h23',timeZone:this.data?.timezone || 'UTC'}).format(new Date(ts*1000));}
  date(ts) {return new Intl.DateTimeFormat(this._hass?.locale?.language || 'en', {month:'short',day:'numeric',timeZone:this.data?.timezone || 'UTC'}).format(new Date(ts*1000));}
  async refresh(force=false) {
    if (!this._hass || !this.isConnected || (this.loading&&!force)) return;
    const request=++this.request; this.loading=true;
    try {const data=await this._hass.callWS({type:'adaptive_occupancy_simulator/dashboard'}); if(request!==this.request)return; this.data=data; if(data.plan_preferences)data.plan_preferences.matches_current=!this.biasesDiffer(data.plan_preferences.light_biases); this.error='';}
    catch(e) {if(request===this.request)this.error=e.code==='unauthorized' ? 'Sign in with a Home Assistant administrator account to view household lighting history.' : (e.message || String(e));}
    finally {if(request===this.request){this.loading=false;this.render();}}
  }
  async action(key) {
    if(this.acting)return;
    const d=this.data;
    if(key==='save_light_preferences'){await this.savePreferences('lights');return;}
    if(key==='save_door_preferences'){await this.savePreferences('doors');return;}
    if(key==='save_phone_preferences'){await this.savePreferences('phone');return;}
    if(key==='discard_light_preferences'){await this.discardPreferences('lights');return;}
    if(key==='discard_door_preferences'){await this.discardPreferences('doors');return;}
    if(key==='discard_phone_preferences'){await this.discardPreferences('phone');return;}
    if(key==='phone_use_dashboard'){this.editPhoneField('dashboard_path',window.location?.pathname||'');this.render();return;}
    if(key==='reset_light_preferences'){for(const entity of d.entities)this.editLightBias(entity.id,0);this.render();return;}
    if(key==='resample') {
      this.acting=true; this.sample=null; const offset=this.offset,shift=this.shift; this.render();
      try {const sample=await this._hass.callWS({type:'adaptive_occupancy_simulator/dashboard',resample:true,day_offset:offset,solar_shift:shift}); if(offset===this.offset&&shift===this.shift)this.sample=sample; this.error='';}
      catch(e){this.error=e.message || String(e);} finally {this.acting=false;this.render();} return;
    }
    if(key==='refresh'){this.refresh(true);return;}
    if(key==='regenerate' && !window.confirm('Replace today’s saved schedule? This changes the plan used by AOS. Use Resample preview for exploration only.'))return;
    const entity=d.controls[key];
    if(!entity){this.error='This AOS control is unavailable. Refresh after the integration finishes loading.';this.render();return;}
    this.acting=true;this.render();
    try {const domain=entity.split('.')[0]; const service=domain==='button'?'press':((key==='enabled'?d.enabled:d.dry_run)?'turn_off':'turn_on'); await this._hass.callService(domain,service,{entity_id:entity}); this.error=''; await this.refresh();}
    catch(e){this.error=e.message || String(e);} finally {this.acting=false;this.render();}
  }
  button(key,text,primary=false,disabled=false) {return `<button data-action="${key}" class="${primary?'primary':''}" ${this.acting||disabled?'disabled':''}>${escapeHTML(text)}</button>`;}
  card(title,body,tools='') {return `<section class="card"><div class="heading"><h2>${title}</h2>${tools}</div>${body}</section>`;}
  metric(title,value,sub='') {return `<div><div class="muted">${title}</div><div class="metric">${value}</div><div class="muted">${sub}</div></div>`;}
  table(headers,rows) {return `<div class="scroll"><table class="table"><thead><tr>${headers.map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;}
  navigation(view) {
    const origin=this.config?.view||'overview';
    if(!['overview','settings','preferences','doors','phone'].includes(view)&&view===origin)return '';
    return `<nav class="toolbar feature-nav" aria-label="AOS tools">${view!==origin?`<button data-view="${origin}" ${this.acting?'disabled':''}>Back to dashboard</button>`:''}${[['preferences','Lighting preferences'],['doors','Door activity'],['phone','Phone status']].map(([key,title])=>`<button data-view="${key}" class="${view===key?'selected':''}" ${view===key?'aria-current="page"':''} ${this.acting?'disabled':''}>${title}</button>`).join('')}</nav>`;
  }
  openView(view) {if(views.includes(view)&&!this.acting){this.localView=view;this.render();}}
  savedBiases() {return Object.fromEntries((this.data?.entities||[]).map(e=>[e.id,Number(this.data?.preferences?.light_biases?.[e.id])||0]));}
  biasesDiffer(applied) {return Object.entries(this.savedBiases()).some(([id,value])=>value!==(Number(applied?.[id])||0));}
  biasNumber(value) {return value?`${value>0?'+':''}${Number(value).toFixed(1)}`:'0.0';}
  biasLabel(value) {return value?`${this.biasNumber(value)} · ${value>0?'More likely':'Less likely'}`:'0.0 · Learned baseline';}
  editLightBias(id,value) {
    if(!this.data?.preferences||!this.data.entities.some(e=>e.id===id)||!Number.isFinite(Number(value)))return;
    if(!this.lightDraft){const saved=this.savedBiases();this.lightDraft={revision:this.data.preferences.revision,base:{...saved},values:{...saved}};}
    this.lightDraft.values[id]=Math.max(-1,Math.min(1,Math.round(Number(value)*10)/10));
    if(!this.preferenceConflicts.lights)this.preferenceFeedback.lights=null;
  }
  editDoorSelection(id,selected) {
    if(!this.data?.preferences)return;
    const saved=this.data.preferences.door_sensors||[];
    if(selected&&!saved.includes(id)&&!this.data.door_candidates?.some(e=>e.id===id))return;
    if(!this.doorDraft)this.doorDraft={revision:this.data.preferences.revision,base:[...saved],values:[...saved]};
    this.doorDraft.values=selected?[...new Set([...this.doorDraft.values,id])]:this.doorDraft.values.filter(e=>e!==id);
    if(!this.preferenceConflicts.doors)this.preferenceFeedback.doors=null;
  }
  savedPhoneSettings() {
    const saved=this.data?.preferences?.phone_status||{};
    return {enabled:saved.enabled===true,targets:[...(saved.targets||[])],dashboard_path:saved.dashboard_path??'/lovelace',countdown:saved.countdown===true};
  }
  beginPhoneEdit() {
    if(!this.phoneDraft){const saved=this.savedPhoneSettings();this.phoneDraft={revision:this.data.preferences.revision,base:{...saved,targets:[...saved.targets]},values:{...saved,targets:[...saved.targets]}};}
    return this.phoneDraft.values;
  }
  editPhoneField(field,value) {
    if(!this.data?.preferences||!['enabled','dashboard_path','countdown'].includes(field))return;
    const values=this.beginPhoneEdit();values[field]=field==='dashboard_path'?String(value):value===true;
    if(!this.preferenceConflicts.phone)this.preferenceFeedback.phone=null;
  }
  editPhoneTarget(id,selected) {
    if(!this.data?.preferences)return;
    const saved=this.savedPhoneSettings(),current=this.phoneDraft?.values||saved;
    if(selected&&(!/^notify\.mobile_app_[a-z0-9_]+$/.test(id)||(!saved.targets.includes(id)&&!this.data.phone_candidates?.some(e=>e.id===id))))return;
    if(selected&&!current.targets.includes(id)&&current.targets.length>=4)return;
    const values=this.beginPhoneEdit();values.targets=selected?[...new Set([...values.targets,id])]:values.targets.filter(e=>e!==id);
    if(!this.preferenceConflicts.phone)this.preferenceFeedback.phone=null;
  }
  phoneValidation() {
    const value=this.phoneDraft?.values||this.savedPhoneSettings(),path=value.dashboard_path;
    if(value.targets.length>4)return 'Select up to four phones.';
    if(value.enabled&&!value.targets.length)return 'Select at least one phone before enabling phone status.';
    if(typeof path!=='string'||path.length>256||path.match(/^\/(?:[A-Za-z0-9][A-Za-z0-9_/-]*)?$/)?.[0]!==path)return 'Use / or a dashboard path starting with a slash followed by a letter or number. Use only letters, numbers, slashes, underscores or hyphens, up to 256 characters. Leave out the server address, query and fragment.';
    return '';
  }
  preferenceDirty(kind) {
    if(kind==='lights')return !!this.lightDraft&&(this.data?.entities||[]).some(e=>(this.lightDraft.values[e.id]||0)!==(this.lightDraft.base[e.id]||0));
    if(kind==='doors')return !!this.doorDraft&&JSON.stringify([...this.doorDraft.values].sort())!==JSON.stringify([...this.doorDraft.base].sort());
    if(kind==='phone'&&this.phoneDraft){const {base,values}=this.phoneDraft;return values.enabled!==base.enabled||values.countdown!==base.countdown||values.dashboard_path!==base.dashboard_path||JSON.stringify([...values.targets].sort())!==JSON.stringify([...base.targets].sort());}
    return false;
  }
  preferenceCanSave(kind) {return (this.preferenceDirty(kind)||!!this.data?.preferences?.error||(kind==='phone'&&!!this.data?.preferences?.phone_error))&&!this.preferenceConflicts[kind]&&!(kind==='phone'&&this.phoneValidation());}
  preferenceStatus(kind) {
    return this.preferenceFeedback[kind]||(kind==='phone'&&this.phoneValidation()?{kind:'error',text:this.phoneValidation()}:null)||{kind:'note',text:this.data?.preferences?.error||(kind==='phone'&&this.data?.preferences?.phone_error)?'The settings shown have not been saved. Review them and select Save.':this.preferenceDirty(kind)?'Unsaved changes.':kind==='lights'?'Saved preferences.':kind==='doors'?'Saved door selection.':'Saved phone settings.'};
  }
  preferenceStatusHTML(kind) {
    const status=this.preferenceStatus(kind);
    return `<p class="status-line ${status.kind==='error'?'error':'note'}" role="${status.kind==='error'?'alert':'status'}" data-preference-status="${kind}">${escapeHTML(status.text)}</p>`;
  }
  updatePreferenceEditor(kind) {
    const status=this.preferenceStatus(kind),line=this.shadowRoot.querySelector(`[data-preference-status="${kind}"]`),editor=preferenceEditors[kind],suffix=editor.suffix;
    if(line){line.textContent=status.text;line.className=`status-line ${status.kind==='error'?'error':'note'}`;line.setAttribute('role',status.kind==='error'?'alert':'status');}
    const save=this.shadowRoot.querySelector(`[data-action="save_${suffix}_preferences"]`),discard=this.shadowRoot.querySelector(`[data-action="discard_${suffix}_preferences"]`);
    if(save)save.disabled=!!this.acting||!this.preferenceCanSave(kind);
    if(discard)discard.disabled=!!this.acting||!this[editor.draft];
    if(kind==='lights')this.shadowRoot.querySelectorAll('[data-bias-reset]').forEach(b=>{b.disabled=!!this.acting||!(this.lightDraft?.values||this.savedBiases())[b.dataset.biasReset];});
    if(kind==='phone'){
      const selected=(this.phoneDraft?.values||this.savedPhoneSettings()).targets;
      this.shadowRoot.querySelectorAll('[data-phone-target]').forEach(input=>{input.disabled=!!this.acting||(!selected.includes(input.dataset.phoneTarget)&&selected.length>=4);});
      const count=this.shadowRoot.querySelector('[data-phone-selection-count]');if(count)count.textContent=`${selected.length} of 4 phones selected`;
    }
  }
  async savePreferences(kind) {
    const editor=preferenceEditors[kind];
    if(!editor||this.acting||!this.preferenceCanSave(kind))return;
    let draft=this[editor.draft];
    if(!draft){
      const revision=this.data.preferences.revision;
      if(kind==='lights'){const values=this.savedBiases();draft=this.lightDraft={revision,base:{...values},values};}
      else if(kind==='doors'){const values=[...(this.data.preferences.door_sensors||[])];draft=this.doorDraft={revision,base:[...values],values};}
      else {this.beginPhoneEdit();draft=this.phoneDraft;}
    }
    const payload={type:'adaptive_occupancy_simulator/set_preferences',expected_revision:draft.revision};
    if(kind==='lights')payload.light_biases=Object.fromEntries(this.data.entities.map(e=>[e.id,draft.values[e.id]??this.savedBiases()[e.id]??0]));
    else if(kind==='doors')payload.door_sensors=[...draft.values].sort();
    else payload.phone_status={...draft.values,targets:[...draft.values.targets].sort()};
    this.acting=true;this.preferenceFeedback[kind]=null;this.render();
    try {
      const result=await this._hass.callWS(payload),saved=result?.preferences;
      if(!saved||!Number.isInteger(saved.revision))throw Error('The saved preference response was incomplete. Refresh before trying again.');
      this.data.preferences=saved;
      // A field-only save advances the other editors without replacing their drafts.
      for(const [otherKind,otherEditor] of Object.entries(preferenceEditors)){const other=this[otherEditor.draft];if(otherKind!==kind&&other?.revision===draft.revision)other.revision=saved.revision;}
      this[editor.draft]=null;
      if(kind==='lights')this.sample=null;
      if(kind==='doors')this.doorPage=0;
      if(this.data.plan_preferences)this.data.plan_preferences={...this.data.plan_preferences,matches_current:!this.biasesDiffer(this.data.plan_preferences.light_biases)};
      this.preferenceConflicts[kind]=false;
      this.preferenceFeedback[kind]={kind:'note',text:kind==='lights'?'Preferences saved. New previews and future plans will use them. The saved schedule has not been replaced.':kind==='doors'?'Monitored doors saved. New events use this selection while AOS is enabled.':'Phone settings saved. Check the request status below for service results.'};
      this.error='';
      await this.refresh(true);
    } catch(e) {
      const conflict=e.code==='preferences_conflict';
      this.preferenceConflicts[kind]=conflict;
      this.preferenceFeedback[kind]={kind:'error',text:conflict?'Preferences changed since you began editing. Your edits are still here. Discard edits to reload the latest saved settings.':`Save could not be confirmed. Your edits are still here. ${e.message||String(e)}`};
      if(conflict)await this.refresh(true);
    } finally {this.acting=false;this.render();}
  }
  async discardPreferences(kind) {
    const editor=preferenceEditors[kind];if(!editor)return;
    this[editor.draft]=null;
    this.preferenceFeedback[kind]=null;this.preferenceConflicts[kind]=false;this.render();
    await this.refresh(true);
  }
  planPreferenceNote() {
    if(!this.data?.preferences)return '';
    const differs=this.data.plan_preferences?.matches_current===false;
    return `<p class="${differs?'warn':'note'}">${differs?'The saved schedule uses earlier lighting preferences.':'Saved preferences apply to newly sampled schedules.'} Saving sliders leaves the saved schedule in place. Use “Replace saved plan” on Schedule to apply them to today’s plan.</p>`;
  }
  previewPreferenceNote(plan,automatic=false) {
    if(!this.data?.preferences||plan?.light_biases==null||!this.biasesDiffer(plan.light_biases))return '';
    return `<p class="warn">This preview uses earlier lighting preferences. ${automatic?'Refresh the dashboard':'Select Resample preview'} to sample with the current saved values.</p>`;
  }
  preferences() {
    const d=this.data;
    if(!d.preferences)return this.card('Lighting preferences','<p>Update and restart AOS to use lighting preferences.</p>');
    const saved=this.savedBiases(),values=this.lightDraft?.values||saved,applied=d.plan_preferences?.light_biases;
    const rows=d.entities.map((e,i)=>{const value=values[e.id]??saved[e.id]??0;return `<div class="preference-row"><div class="tools"><div><label for="aos-bias-${i}"><strong>${escapeHTML(this.name(e.id))}</strong></label><div class="muted">${d.preferences.error?'Current setting':'Saved'}: ${this.biasNumber(saved[e.id])}${applied?` · Current plan: ${this.biasNumber(Number(applied[e.id])||0)}`:''}</div></div><button data-bias-reset="${escapeHTML(e.id)}" ${this.acting||!value?'disabled':''}>Reset to baseline</button></div><div class="slider"><input id="aos-bias-${i}" data-bias="${escapeHTML(e.id)}" type="range" min="-1" max="1" step="0.1" value="${value}" aria-valuetext="${escapeHTML(this.biasLabel(value))}" list="aos-bias-ticks" ${this.acting?'disabled':''}/><output for="aos-bias-${i}">${escapeHTML(this.biasLabel(value))}</output></div><div class="bias-scale"><span>−1.0 · Less likely</span><span>0.0 · Learned baseline</span><span>+1.0 · More likely</span></div></div>`;});
    return this.card('Likelihood by light',`<p>Start at 0.0 to follow each light’s learned baseline. Move toward +1.0 to favor that light in new random schedules, or toward −1.0 to make it less likely. These are relative preferences, not percentages or guaranteed on/off states.</p><datalist id="aos-bias-ticks"><option value="-1"></option><option value="0"></option><option value="1"></option></datalist>${rows.join('')||'<div class="empty">Choose lighting targets in AOS configuration first.</div>'}<div class="toolbar preference-actions">${this.button('save_light_preferences','Save preferences',true,!this.preferenceCanSave('lights'))}${this.button('discard_light_preferences','Discard edits',false,!this.lightDraft)}${this.button('reset_light_preferences','Set all to baseline',false,!d.entities.length)}</div>${this.preferenceStatusHTML('lights')}<p class="note">Preferences reweight supported historical patterns. Available history, lights that tend to be used together, and existing safety limits can restrict the effect. Learning and the observed transition matrix remain based on your actual history.</p>`)+this.card('Saved plan and previews',this.planPreferenceNote()+'<p class="note">Save before sampling a new preview. Unsaved edits do not affect previews. Future daily plans use the saved values.</p>','<div class="toolbar"><button data-view="schedule">Open Schedule</button></div>');
  }
  doorState(value) {const state=String(value||'unknown');return ({on:'Open',off:'Closed',open:'Open',closed:'Closed',unknown:'Unknown',unavailable:'Unavailable',opening:'Opening',closing:'Closing'})[state]||label(state);}
  doorOptions() {
    const saved=this.data.preferences.door_sensors||[],selected=this.doorDraft?.values||saved,map=new Map((this.data.door_candidates||[]).map(e=>[e.id,e]));
    for(const id of new Set([...saved,...selected]))if(!map.has(id))map.set(id,{id,name:this.name(id),state:this._hass?.states?.[id]?.state||'unavailable'});
    const query=this.doorSearch.toLocaleLowerCase().trim(),candidates=[...map.values()].sort((a,b)=>this.name(a.id).localeCompare(this.name(b.id))).filter(e=>!query||`${this.name(e.id)} ${e.id}`.toLocaleLowerCase().includes(query));
    return candidates.map(e=>`<label class="door-option"><input type="checkbox" data-door-entity="${escapeHTML(e.id)}" ${selected.includes(e.id)?'checked':''} ${this.acting?'disabled':''}/><span><strong>${escapeHTML(this.name(e.id))}</strong><small>${escapeHTML(e.id)} · ${escapeHTML(this.doorState(e.state))}</small></span></label>`).join('')||`<div class="empty">${query?'No contacts match this search.':'No supported door contacts are currently available. Door, window and opening contacts, plus door, garage and gate covers, can be selected here.'}</div>`;
  }
  bindDoorChoices() {
    this.shadowRoot.querySelectorAll('[data-door-entity]').forEach(input=>input.addEventListener('change',e=>{this.editDoorSelection(e.target.dataset.doorEntity,e.target.checked);this.updatePreferenceEditor('doors');}));
  }
  doors() {
    const d=this.data;
    if(!d.preferences||!d.door_activity)return this.card('Door activity','<p>Update and restart AOS to use the door activity journal.</p>');
    const journal=d.door_activity,saved=d.preferences.door_sensors||[],events=[...(journal.events||[])].sort((a,b)=>Date.parse(b.time)-Date.parse(a.time)),perPage=50;
    this.doorPage=Math.max(0,Math.min(this.doorPage,Math.max(0,Math.ceil(events.length/perPage)-1)));
    const first=this.doorPage*perPage,last=Math.min(events.length,first+perPage),page=events.slice(first,last);
    const sensors=saved.map(id=>journal.sensors?.find(e=>e.id===id)||d.door_candidates?.find(e=>e.id===id)||{id,state:'unavailable'});
    const logging=!saved.length?'No doors selected':journal.logging?'Recording while AOS is enabled':'Paused · AOS is disabled';
    const rows=page.map(event=>{const stamp=Date.parse(event.time)/1000;return `<tr><td>${Number.isFinite(stamp)?escapeHTML(this.date(stamp))+'<br>'+this.clock(stamp,true):'Unknown time'}</td><td>${escapeHTML(this.name(event.entity))}</td><td>${escapeHTML(this.doorState(event.state))}</td><td>${event.dry_run?'Dry run':'Live AOS'}</td></tr>`;});
    return this.card('Choose monitored doors',`<p>Select the contacts whose reported open/closed changes you want to record while AOS is enabled. Door monitoring is read-only, and it also records real sensor events during dry run.</p>${journal.error?`<p class="error" role="alert">Door journal: ${escapeHTML(journal.error)}</p>`:''}<input class="door-search" type="search" data-door-search aria-label="Find door contacts" placeholder="Find by name or entity" value="${escapeHTML(this.doorSearch)}" ${this.acting?'disabled':''}/><div class="door-options" role="group" aria-label="Door contacts to monitor">${this.doorOptions()}</div><div class="toolbar preference-actions">${this.button('save_door_preferences','Save monitored doors',true,!this.preferenceCanSave('doors'))}${this.button('discard_door_preferences','Discard edits',false,!this.doorDraft)}</div>${this.preferenceStatusHTML('doors')}`)+this.card('Current reported door states',`${sensors.length?this.table(['Door','Reported state'],sensors.map(e=>`<tr><td>${escapeHTML(this.name(e.id))}</td><td>${escapeHTML(this.doorState(e.state))}</td></tr>`)):'<div class="empty">Choose doors above and save your selection to start monitoring.</div>'}<p class="note">Current reports are separate from the event journal. Unknown, unavailable and moving states are shown as reported.</p>`,`<span class="pill"><i class="dot"></i>${logging}</span>`)+this.card('Door activity journal',`${rows.length?this.table(['Time','Door','Reported state','AOS mode'],rows):'<div class="empty">No recorded door changes yet.</div>'}<div class="tools journal-footer"><span class="muted">${events.length?`${first+1}–${last} of ${events.length} retained events`:'0 retained events'} · Newest first</span><div class="toolbar"><button data-door-page="previous" ${!this.doorPage||this.acting?'disabled':''}>Previous</button><button data-door-page="next" ${last>=events.length||this.acting?'disabled':''}>Next</button></div></div><p class="note">Up to ${Number(journal.limit)||500} recent events are retained, including after AOS stops or the selection changes. Times use ${escapeHTML(d.timezone)}. Entries describe sensor reports, not who used a door.</p>`);
  }
  phoneOptions() {
    const saved=this.savedPhoneSettings(),selected=(this.phoneDraft?.values||saved).targets,map=new Map((this.data.phone_candidates||[]).map(e=>[e.id,e]));
    for(const id of new Set([...saved.targets,...selected]))if(!map.has(id))map.set(id,{id,name:label(id.replace(/^notify\.mobile_app_/,'')),available:false});
    return [...map.values()].sort((a,b)=>String(a.name||a.id).localeCompare(String(b.name||b.id))).map(target=>`<label class="door-option"><input type="checkbox" data-phone-target="${escapeHTML(target.id)}" ${selected.includes(target.id)?'checked':''} ${this.acting||(!selected.includes(target.id)&&selected.length>=4)?'disabled':''}/><span><strong>${escapeHTML(target.name||target.id)}</strong><small>${escapeHTML(target.id)}${target.available===false?' · Service unavailable':''}</small></span></label>`).join('')||'<div class="empty">No Companion app notification services are available yet. Register the phone with the Home Assistant Companion app, then refresh this panel.</div>';
  }
  phoneTime(value,seconds=false) {
    if(value==null||value==='')return '—';
    const stamp=typeof value==='number'?value:Date.parse(value)/1000;
    return Number.isFinite(stamp)?escapeHTML(`${this.date(stamp)} ${this.clock(stamp,seconds)}`):'—';
  }
  phone() {
    const d=this.data,p=d.phone_status;
    if(!d.preferences?.phone_status||!p)return this.card('Phone status','<p>Update and restart AOS to configure ongoing phone status.</p>');
    const saved=this.savedPhoneSettings(),values=this.phoneDraft?.values||saved,preview=p.preview||{};
    const status=({disabled:'Phone status is off',aos_disabled:'Waiting for AOS to be enabled',outside_window:'Waiting for a lighting window',active:'Lighting window active',storage_error:'Phone status storage needs attention',closing:'Closing previous phone status'})[p.status]||label(p.status);
    const setup=this.card('Set up phone status',`<p>Show an ongoing AOS status on selected Companion app phones around the saved lighting schedule. It follows scheduled lighting periods and requests dismissal when a period ends or AOS stops.</p>${d.preferences.phone_error?`<p class="error" role="alert">Saved phone settings: ${escapeHTML(d.preferences.phone_error)}</p>`:''}<label class="phone-toggle"><input type="checkbox" data-phone-field="enabled" ${values.enabled?'checked':''} ${this.acting?'disabled':''}/><span><strong>Enable ongoing phone status</strong><small>Saving enabled settings while AOS is enabled during a lighting window may start or update the selected phones.</small></span></label><h3>Select up to four phones</h3><div class="door-options" role="group" aria-label="Companion app phones">${this.phoneOptions()}</div><p class="note" data-phone-selection-count>${values.targets.length} of 4 phones selected</p><div class="phone-field"><label for="aos-phone-path"><strong>Dashboard to open from the phone</strong></label><input class="phone-path" id="aos-phone-path" data-phone-field="dashboard_path" type="text" maxlength="256" spellcheck="false" autocomplete="off" autocapitalize="none" aria-describedby="aos-phone-path-help" value="${escapeHTML(values.dashboard_path)}" placeholder="/lovelace" ${this.acting?'disabled':''}/><div class="tools"><span class="muted" id="aos-phone-path-help">Use your dashboard path, for example /aos-dashboard/overview. Leave out the server address.</span>${this.button('phone_use_dashboard','Use this dashboard')}</div></div><label class="phone-toggle"><input type="checkbox" data-phone-field="countdown" ${values.countdown?'checked':''} ${this.acting?'disabled':''}/><span><strong>Show countdown to the next planned action</strong><small>On iPhone the timer can replace the status text. Countdown is omitted while AOS is paused or in dry run.</small></span></label><div class="toolbar preference-actions">${this.button('save_phone_preferences','Save phone settings',true,!this.preferenceCanSave('phone'))}${this.button('discard_phone_preferences','Discard edits',false,!this.phoneDraft)}</div>${this.preferenceStatusHTML('phone')}<p class="note">Requires a compatible Home Assistant Companion app, iOS 17.2+ or Android 16+, and access to Home Assistant while away. iPhone availability can depend on the app version, including beta support. The initial notification may alert even when updates are quiet. <a href="https://github.com/mjahore/adaptive-occupancy-simulator/blob/main/docs/DASHBOARDS.md#phone-status" target="_blank" rel="noopener noreferrer">Phone setup and behavior</a></p>`,`<span class="pill"><i class="dot"></i>Saved: ${saved.enabled?'Enabled':'Off'}</span>`);
    const count=value=>Number.isFinite(Number(value))?Number(value).toLocaleString():'—',next=preview.next_action;
    const windows=[p.window?`<div><small>Current lighting window</small>${this.phoneTime(p.window.start)} – ${this.phoneTime(p.window.end)}</div>`:'',p.next_window?`<div><small>Next lighting window</small>${this.phoneTime(p.next_window.start)} – ${this.phoneTime(p.next_window.end)}</div>`:'',p.next_update?`<div><small>Next update check</small>${this.phoneTime(p.next_update)}</div>`:''].join('');
    const summary=this.card('Status preview',`<div class="phone-preview"><div class="eyebrow">AOS · read-only preview</div><h3>${escapeHTML(preview.title||'Adaptive Occupancy Simulator')}</h3><p>${escapeHTML(preview.message||'Waiting for current AOS status.')}</p><div class="muted">${preview.dry_run?'Dry run · ':''}${count(preview.reported_on)} reported on · ${count(preview.unknown)} unknown</div>${next?`<p class="muted">Next planned action: ${escapeHTML(next.name||this.name(next.entity))} ${next.on?'on':'off'} · ${this.phoneTime(next.time)}</p>`:''}</div>${windows?`<div class="phone-windows">${windows}</div>`:''}<p class="note">This preview reads the current AOS state without sending a phone request. The phone layout depends on its app and operating system. Listed actions are planned, and light counts use Home Assistant’s reported states.</p>`,`<span class="pill"><i class="dot"></i>${escapeHTML(status)}</span>`);
    const rows=(p.targets||[]).map(target=>`<tr><td>${escapeHTML(target.name||target.id)}<br><small>${escapeHTML(target.id)}${target.available===false?' · Service unavailable':''}</small></td><td>${count(target.requests_today)} / ${count(p.daily_limit)}</td><td><small>Last request</small><br>${target.last_request?this.phoneTime(target.last_request,true):'No request yet'}<br><small>Last service completion</small><br>${target.last_completed?this.phoneTime(target.last_completed,true):'No completion recorded'}</td><td>${escapeHTML(target.error||'No error recorded')}${target.cooldown_until?`<div class="note tight">Cooldown until ${this.phoneTime(target.cooldown_until,true)}</div>`:''}</td></tr>`);
    return setup+summary+this.card('Phone request status',`${p.error?`<p class="error" role="alert">${escapeHTML(p.error)}</p>`:''}${rows.length?this.table(['Phone','AOS requests today','Request / completion','Last error'],rows):'<div class="empty">No phone request details yet.</div>'}<p class="note">Service completion means Home Assistant’s notification action returned. It does not confirm that a phone received or displayed the update. Request counts reset at midnight UTC; timestamps above use ${escapeHTML(d.timezone)}.</p>`);
  }
  executionHealth(compact=false) {
    const d=this.data,e=d.execution;
    if(!e)return '';
    const c=e.counters||{},number=v=>Number.isFinite(Number(v))?Number(v).toLocaleString():'0';
    const pending=Number(e.pending)||0,cooling=Number(e.cooldowns)||0,mismatches=Number(e.mismatches)||0;
    let body=`<div class="grid">${this.metric('Service attempts',number(c.attempts))}${this.metric('Reported confirmations',number(c.confirmed))}${this.metric('Retry attempts',number(c.retries))}${this.metric('Recovered operations',number(c.recovered))}</div><p class="${cooling||mismatches?'warn':'note'}">${pending} pending · ${cooling} device cooldowns · ${mismatches} requested/reported mismatches · ${number(c.failures)} failures recorded</p>`;
    const devices=Object.entries(e.devices||{});
    const attention=devices.filter(([,r])=>r.cooldown_until>d.now || (r.desired!=null && (r.reported!==(r.desired?'on':'off') || ['cooldown','unavailable','retry_wait','limit','dwell'].includes(r.status))));
    const rows=compact?attention.slice(0,6):devices;
    if(rows.length)body+=this.table(['Target','Requested / reported','Progress','Last result'],rows.map(([id,r])=>{
      const requested=r.desired==null?'No active target':r.desired?'on':'off';
      const until=r.cooldown_until>d.now?`<br><small>Cooldown until ${this.clock(r.cooldown_until)}</small>`:'';
      const confirmed=r.confirmed_at?`<br><small>Last report confirmed ${escapeHTML(this.date(r.confirmed_at))} ${this.clock(r.confirmed_at)}</small>`:'';
      return `<tr><td>${escapeHTML(this.name(id))}</td><td>${escapeHTML(requested)} / ${escapeHTML(r.reported||'unknown')}</td><td>${escapeHTML(label(r.status||'stopped'))}${r.attempt?`<br><small>Attempt ${number(r.attempt)}</small>`:''}${until}</td><td>${escapeHTML(r.last_error||'—')}${confirmed}</td></tr>`;
    }));
    if(compact&&attention.length>6)body+='<p class="note">Open Live Activity for all affected devices.</p>';
    body+='<p class="note">Counts are since this integration started. Confirmation means Home Assistant reported the requested on/off state; it does not verify physical illumination. No active target means AOS is not requesting changes. Device failures and retries are isolated; the other lights continue when household interlocks permit.</p>';
    return this.card('Device execution',body);
  }
  timeline(plan) {
    const d=this.data;
    if(!plan || !plan.events) return `<div class="empty">${d.ready?'No supported lighting actions for this day yet.':'Not enough supported history for this chart yet. Exploratory samples need two observed dates per target; execution uses the configured minimum.'}</div>`;
    // Use UTC positions with local labels so 23/25-hour DST days are truthful.
    let start=plan.start, end=plan.end;
    if(!this.fullDay) {for(let t=start;t<end;t+=1800){if(this.clock(t)==='16:00'){start=t;break;}}}
    const left=164,width=796,height=plan.rows.length*46+65, x=t=>left+(t-start)/(end-start)*width;
    let svg=`<svg class="chart" viewBox="0 0 1000 ${height}" role="img" aria-label="Lighting on intervals for ${escapeHTML(plan.day)}"><title>Planned illumination, not confirmed physical light state</title>`;
    plan.rows.forEach((row,i)=>{const y=22+i*46;svg+=`<text x="150" y="${y+20}" text-anchor="end"><title>${escapeHTML(this.name(row.entity))}</title>${escapeHTML(this.name(row.entity).length>20?this.name(row.entity).slice(0,19)+'…':this.name(row.entity))}</text><rect class="track" x="${left}" y="${y}" width="${width}" height="30" rx="6"/>`;row.intervals.forEach(b=>{const a=Math.max(start,b.start),z=Math.min(end,b.end);if(z<=a)return; svg+=`<rect class="bar ${plan.kind==='saved'&&b.end<d.now?'past':''}" x="${x(a)}" y="${y}" width="${Math.max(2,x(z)-x(a))}" height="30" rx="5"><title>${escapeHTML(this.name(row.entity))}: ${this.clock(b.start)}–${this.clock(b.end)} · ${escapeHTML(label(b.source))}</title></rect>`;});
      if(plan.kind==='saved')for(const event of (d.activity||[])){
        const stamp=Date.parse(event.time)/1000;
        if(event.entity!==row.entity||event.result!=='confirmed'||!['on','off'].includes(event.action)||!Number.isFinite(stamp)||stamp<start||stamp>=end||stamp>d.now)continue;
        svg+=`<circle cx="${x(stamp)}" cy="${y+15}" r="5" fill="${event.action==='on'?'#218866':'var(--ha-card-background,#fff)'}" stroke="#218866" stroke-width="2"><title>${escapeHTML(this.name(row.entity))} · Home Assistant reported ${event.action} at ${this.clock(stamp)}; not physical verification</title></circle>`;
      }
    });
    const ticks=this.fullDay?6:4;
    for(let i=0;i<=ticks;i++){const t=start+(end-start)*i/ticks;svg+=`<line class="line" x1="${x(t)}" x2="${x(t)}" y1="14" y2="${height-39}"/><text class="small" x="${x(t)}" y="${height-13}" text-anchor="middle">${i===ticks?'24:00':this.clock(t)}</text>`;}
    for(const [kind,color] of [['sunrise','#b99349'],['sunset','#dba53a'],['now','#5895e2']]) {const t=kind==='now'?d.now:plan[kind]; if(t!=null&&t>start&&t<end){svg+=`<line x1="${x(t)}" x2="${x(t)}" y1="6" y2="${height-38}" stroke="${color}" stroke-width="${kind==='now'?2.5:1.5}" ${kind!=='now'?'stroke-dasharray="6 5"':''}><title>${kind} ${this.clock(t)}</title></line>`;}}
    return `<div class="scroll">${svg}</svg></div><div class="legend"><span><i class="swatch" style="background:#dba53a"></i>Planned on</span><span><i class="swatch" style="background:#5895e2"></i>Current time</span>${plan.kind==='saved'?'<span><i class="swatch" style="background:#218866;border-radius:50%"></i>Reported on confirmation</span><span><i class="swatch" style="border:2px solid #218866;border-radius:50%"></i>Reported off confirmation</span>':''}<span>Sunrise ${this.clock(plan.sunrise)} · Sunset ${this.clock(plan.sunset)}</span></div>${plan.kind==='saved'?'<p class="note">Green markers show confirmations retained in the recent activity log only. A missing marker does not prove failure; older events may have rolled out of the log. Markers are individual reports, not continuous measured on periods.</p>':''}`;
  }
  heatmap() {
    const h=this.data.history, left=164,cell=32,width=768,height=h.rows.length*43+47;
    if(!h.frames)return '<div class="empty">No eligible history yet. Keep AOS off while you are home and check Learning below.</div>';
    let svg=`<svg class="chart" viewBox="0 0 980 ${height}" role="img" aria-label="Hourly probability of lights being on during eligible occupied observations"><defs><pattern id="missing" width="5" height="5" patternUnits="userSpaceOnUse"><path d="M0 5L5 0" stroke="var(--divider-color,#ddd)"/></pattern></defs>`;
    h.rows.forEach((row,i)=>{const y=i*43+4;svg+=`<text x="150" y="${y+23}" text-anchor="end">${escapeHTML(this.name(row.entity).slice(0,20))}</text>`;row.on[this.group].forEach((n,hour)=>{const total=row.totals[this.group];const p=total[hour]?n/total[hour]:null;svg+=`<rect x="${left+hour*cell}" y="${y}" width="29" height="34" rx="3" fill="${p===null?'url(#missing)':'#dba53a'}" fill-opacity="${p===null?1:.07+.93*p}"><title>${escapeHTML(this.name(row.entity))} · ${hour}:00 · ${p===null?'No eligible observations':pct(p)+' on; '+n+'/'+total[hour]+' samples'}</title></rect>`;});});
    for(const hour of [0,6,12,18,24])svg+=`<text class="small" x="${left+hour*cell}" y="${height-5}" text-anchor="middle">${hour}:00</text>`;
    return `<div class="scroll">${svg}</svg></div><div class="legend"><span><i class="swatch" style="background:#dba53a22"></i>Usually off</span><span><i class="swatch" style="background:#dba53a"></i>Usually on</span><span>Hatching = no data</span></div><p class="note">Known devices in qualified partial observations count independently. Unknown states never count as off. These are observed fractions, not forecasts. Hours use ${escapeHTML(this.data.timezone)}; repeated DST hours share a bin.</p>`;
  }
  filters() {return `<div class="toolbar">${[['all','All days'],['weekday','Weekdays'],['weekend','Weekends']].map(([k,v])=>`<button data-group="${k}" class="${this.group===k?'selected':''}">${v}</button>`).join('')}</div>`;}
  coverage() {
    const days=this.data.history.days, recent=days.slice(-60);
    // Include missing dates between observations, not fabricated zero-light observations.
    const blocks=[];
    if(recent.length){let date=new Date(recent[0].date+'T12:00:00Z');const last=recent.at(-1).date;const map=new Map(recent.map(d=>[d.date,d]));while(date.toISOString().slice(0,10)<=last&&blocks.length<730){const key=date.toISOString().slice(0,10),d=map.get(key);blocks.push(`<span class="${d?'':'gap'}" style="height:${d?Math.max(5,64*d.samples/d.expected):4}px" title="${key}: ${d?`${Math.round(d.samples/d.expected*100)}% of day eligible`:'no eligible samples'}"></span>`);date.setUTCDate(date.getUTCDate()+1);}}
    return `<div class="coverage">${blocks.join('')}</div><div class="heading muted"><span>${recent[0]?.date || 'No observations'}</span><span>${recent.at(-1)?.date || ''}</span></div><p class="note">Eligible coverage per local day, adjusted for DST. Latest 60 observed dates with gaps shown. A date with partial coverage can count toward readiness.</p>`;
  }
  solar() {
    const rows=this.data.history.solar;
    return rows.map(r=>{const v=r.difference;const l=v==null?50:50+Math.min(0,v)*50,w=v==null?0:Math.abs(v)*50;
      return `<div class="solar-row"><span>${escapeHTML(this.name(r.entity))}</span><div class="solar-track"><span class="solar-zero"></span><span class="solar-fill" style="left:${l}%;width:${w}%"></span>${r.interval?`<span class="solar-ci" style="left:${50+r.interval[0]*50}%;width:${(r.interval[1]-r.interval[0])*50}%" title="95% day-bootstrap interval"></span>`:''}</div><span class="right">${v==null?'No paired days':`${v>=0?'+':''}${Math.round(v*100)} pp`}<br><small class="muted">${r.days} paired days${r.interval?` · ${Math.round(r.interval[0]*100)} to ${Math.round(r.interval[1]*100)}`:' · CI pending'}</small></span></div>`;
    }).join('')+`<div class="heading muted"><span>More daytime use ←</span><span>→ More nighttime use</span></div><p class="note">Night-on fraction minus day-on fraction, averaged across days with at least 15 eligible minutes in both. Night: solar elevation below −6°; day: above 6°. Whiskers are an approximate 95% interval from 400 whole-day bootstrap samples, available after 7 paired days. This association includes time-of-day routines; it does not measure a causal sunlight effect.</p>`;
  }
  overview() {
    const d=this.data,days=d.model.best_target_days||d.model.eligible_days||0;
    return this.card('Overview and controls',`<div class="grid">${this.metric('Most-observed target',`${days}<small> / ${d.minimum_days} days</small>`,d.ready?label(d.model.mode):'Collecting normal at-home activity')}${this.metric('Lighting targets',d.entities.length,'Lights and lighting switches')}${this.metric('Sunset today',this.clock(d.schedule.sunset),escapeHTML(d.timezone))}${this.metric('Today’s plan',d.schedule.events,'Scheduled commands')}</div><div class="progress"><span style="width:${Math.min(100,100*days/d.minimum_days)}%"></span></div><div class="tools"><span class="pill ${d.ready?'':'gold'}"><i class="dot"></i>${escapeHTML(label(d.status))}</span><div class="toolbar">${this.button('enabled',d.enabled?'Disable AOS':'Enable AOS')}${this.button('dry_run',d.dry_run?'Dry run: on':'Dry run: off',false,d.enabled)}${this.button('stop','Stop')}</div></div><p class="note">AOS learns while disabled and someone is home. Every return cancels future commands and leaves lighting unchanged. Stop AOS before changing dry run.</p>`)+this.executionHealth(true)+this.card('Today’s lighting schedule',this.timeline(d.schedule),this.rangeToggle())+this.card('Historical lighting patterns',this.heatmap(),this.filters())+this.card('Solar association',this.solar());
  }
  rangeToggle() {return `<button data-range="toggle">${this.fullDay?'Show evening':'Show full day'}</button>`;}
  schedule() {
    const d=this.data,p=this.sample;
    const saved=this.card('Today · saved execution plan',this.timeline(d.schedule)+`<p class="note">Gold bars show desired on intervals, capped by maximum-on limits. Faded bars are elapsed planned time, not proof of execution. Safety checks and manual overrides may skip commands. Only “Replace saved plan” changes this plan.</p>`+this.planPreferenceNote(),`<div class="toolbar">${this.rangeToggle()}<button data-view="preferences">Lighting preferences</button>${this.button('regenerate','Replace saved plan')}</div>`);
    const tomorrow=this.card('Tomorrow · provisional preview',this.timeline(d.tomorrow)+this.previewPreferenceNote(d.tomorrow,true)+`<p class="note">An exploratory sample for ${escapeHTML(d.tomorrow.day)}. Tomorrow’s actual execution plan is generated separately and can differ.</p>`);
    const preview=this.card('Explore a synthetic day',`${this.preferenceDirty('lights')?'<p class="warn">You have unsaved lighting preference edits. Previews use saved preferences.</p>':''}<div class="tools"><span class="muted">Real AOS model · preview only</span><select data-preview-day aria-label="Preview day" ${this.acting?'disabled':''}><option value="0" ${this.offset===0?'selected':''}>Today</option><option value="1" ${this.offset===1?'selected':''}>Tomorrow</option></select></div><label class="slider"><span class="muted">Solar shift</span><input data-solar-shift aria-label="Solar shift in minutes" ${this.acting?'disabled':''} type="range" min="-120" max="120" step="15" value="${this.shift}"/><output data-solar-output>${this.shift>=0?'+':''}${this.shift} minutes</output></label>${p?this.timeline(p)+this.previewPreferenceNote(p):'<div class="empty">Select Resample preview to draw a new day without changing your saved schedule.</div>'}${p?`<div class="grid" style="margin-top:24px">${this.metric('Lighting events',p.events)}${this.metric('Targets with on periods',p.lit_targets)}${this.metric('Model support',pct(p.supported_slots/p.total_slots))}${this.metric('Preview sunset',this.clock(p.sunset))}</div>`:''}<p class="note">Changing the solar slider resamples with shifted solar conditioning. It does not change the real sunset, model training, saved plan or lights. Dinner and bedtime are not inferred by this model.</p>`,this.button('resample',this.acting?'Sampling…':'↝ Resample preview',true,(d.model.best_target_days||0)<2));
    return saved+this.executionHealth(true)+tomorrow+preview;
  }
  learning() {
    const d=this.data;
    return this.card('Historical learning',this.heatmap(),this.filters())+this.importCard()+this.card('Observation coverage',`<div class="grid">${this.metric('Eligible observations',d.history.frames.toLocaleString())}${this.metric('Dates with usable data',d.history.days.length)}${this.metric('Complete joint days',d.model.eligible_days||0)}${this.metric('Required days',d.minimum_days)}</div>${this.coverage()}`)+this.card('Learning status',`<span class="pill"><i class="dot"></i>${escapeHTML(label(d.learning_status||d.learning_reason||'learning'))}</span>${d.unknown_targets.length?`<p>Currently unknown: ${d.unknown_targets.map(x=>escapeHTML(this.name(x))).join(', ')}</p>`:''}<p class="note">Import reads only retained Recorder history. Retrain updates the model without replacing an existing daily plan. Legacy automation periods and explicit exclusions do not contribute to these charts.</p>`,`<div class="toolbar">${this.button('import_history','Import history',false,d.busy)}${this.button('retrain','Retrain',false,d.busy)}</div>`)+this.card('Typical on periods',this.table(['Target','Median duration','Complete observed runs'],d.history.rows.map(r=>`<tr><td>${escapeHTML(this.name(r.entity))}</td><td>${r.median_on_minutes==null?'Not enough evidence':r.median_on_minutes+' min'}</td><td>${r.complete_runs}</td></tr>`))+`<p class="note">Only on periods with observed off states on both sides count. History gaps and archive boundaries are censored.</p>`);
  }
  importCard() {
    const d=this.data,r=d.import_report||{},rows=Object.entries(r.entities||{}).sort((a,b)=>b[1].unknown_intervals-a[1].unknown_intervals);
    return this.card('Recorder import · what was usable',`<div class="grid">${this.metric('Lookback',d.settings.import_days+'<small> days</small>')}${this.metric('Complete frames',d.history.complete_frames)}${this.metric('Partial baseline frames',d.history.partial_frames)}${this.metric('Baseline-ready targets',d.model.baseline_ready_targets||0)}</div><p class="note">${r.start?'Latest scan: '+escapeHTML(r.start)+' to '+escapeHTML(r.end):'Import history to populate the per-entity report.'} Each interval is five minutes. Counts can overlap between entities; this scan is separate from archived exclusion counts.</p>${this.table(['Entity','Unknown intervals','Chunks without records','Usable dates'],rows.map(([id,row])=>`<tr><td>${escapeHTML(this.name(id))}<br><small>${escapeHTML(id)}</small></td><td>${row.unknown_intervals}</td><td>${row.missing_chunks} / ${r.chunks}</td><td>${d.baseline_days[id]??'—'}</td></tr>`))}<p class="note">Import uses the configured lookback, not the entire Recorder database. Missing history cannot be reconstructed. Unknown lights retain observations of their known neighbors; unknown legacy automation states are not assumed safe.</p>`,this.button('import_history','Import history',false,d.busy));
  }
  activity() {
    const d=this.data;
    const rows=d.activity.slice(0,50).map(a=>`<tr><td>${escapeHTML(this.date(Date.parse(a.time)/1000))}<br>${this.clock(Date.parse(a.time)/1000)}</td><td>${a.entity?escapeHTML(this.name(a.entity)):''}${a.detail?`<div class="note tight">${escapeHTML(a.detail)}</div>`:''}</td><td>${escapeHTML(label(a.result))}${a.action?' · '+escapeHTML(a.action):''}</td><td>${escapeHTML(label(a.source))}</td></tr>`);
    return this.executionHealth()+this.card('Live activity',this.table(['Time','Target / detail','Decision','Source'],rows)+(d.activity.length?'':'<div class="empty">No decisions recorded yet.</div>')+'<p class="note">“Called” means the service handler completed; “confirmed” means the requested state was reported. Retry and failure details identify the affected target. Dry-run “would call” entries send no command.</p>',this.button('stop','Stop'))+this.card('Manual override pauses',this.table(['Target','Until'],Object.entries(d.overrides).filter(([,t])=>t>d.now).map(([id,t])=>`<tr><td>${escapeHTML(this.name(id))}</td><td>${this.clock(t)}</td></tr>`)),this.button('clear_overrides','Clear overrides'));
  }
  history() {const d=this.data;return this.importCard()+this.card('History and exclusions',this.table(['Reason','Archived intervals'],Object.entries(d.reasons).map(([r,n])=>`<tr><td>${escapeHTML(label(r||'eligible before explicit exclusions'))}</td><td>${n}</td></tr>`))+`<p class="note">These are archive ingestion reasons. light_unknown intervals may now contribute known devices to the provisional baseline. Legacy-unknown intervals stay quarantined. Explicit exclusions apply afterward.</p>`)+this.card('Explicit excluded periods',this.table(['Start','End','Reason'],d.exclusions.map(e=>`<tr><td>${this.date(e.start)} ${this.clock(e.start)}</td><td>${e.end>20000000000?'Open session':this.date(e.end)+' '+this.clock(e.end)}</td><td>${escapeHTML(e.reason)}</td></tr>`)))+this.card('Add an exclusion',`<p>In Developer Tools → Actions, choose <strong>Adaptive Occupancy Simulator: Exclude historical period</strong>. Enter start and end timestamps with timezone offsets and a reason.</p><p class="note">This stops AOS and rebuilds the model without the period. Selected legacy automations must remain present and off. Historical charts never treat missing evidence as lights being off.</p>`);}
  matrix() {
    const m=this.data.transitions;
    if(!m?.total)return '<div class="empty">No complete observed lighting transitions yet. Partial history can support the baseline, but unknown devices are not filled in to invent a joint transition matrix.</div>';
    const names=m.states.map((s,i)=>s.mask===null?'Other':!s.entities.length?'All off':s.entities.length===1?this.name(s.entities[0]):`State ${i+1}`);
    const short=n=>n.length>18?n.slice(0,17)+'…':n;
    const cell=66,left=168,top=140,size=m.states.length,width=left+size*cell+90,height=top+size*cell+30;
    let svg=`<svg class="chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Observed lighting transition probability matrix"><title>Rows: current lighting combination. Columns: next observed combination. Probabilities are conditional on a completed state change.</title>`;
    names.forEach((name,i)=>{const x=left+i*cell+cell/2;svg+=`<text transform="translate(${x},${top-15}) rotate(-45)" text-anchor="start"><title>${escapeHTML(name)}</title>${escapeHTML(short(name))}</text>`;});
    svg+=`<text class="small" x="${left+size*cell+12}" y="${top-14}">Count</text>`;
    m.rows.forEach((row,i)=>{const y=top+i*cell;svg+=`<text x="${left-12}" y="${y+cell/2+5}" text-anchor="end">${escapeHTML(short(names[i]))}</text><text class="small" x="${left+size*cell+18}" y="${y+cell/2+5}">${row.total}</text>`;
      row.probabilities.forEach((p,j)=>{const x=left+j*cell;svg+=`<g><title>${escapeHTML(names[i])} → ${escapeHTML(names[j])}: ${p==null?'No outgoing evidence':pct(p)+'; '+row.counts[j]+'/'+row.total+' transitions'}</title><rect x="${x}" y="${y}" width="${cell-4}" height="${cell-4}" rx="5" fill="#5895e2" fill-opacity="${p==null?.03:.06+.8*p}"/><text x="${x+cell/2-2}" y="${y+cell/2+4}" text-anchor="middle">${p==null?'—':p.toFixed(2)}</text></g>`;});});
    svg+='</svg>';
    const rows=m.states.map((s,i)=>`<tr><td>${escapeHTML(names[i])}</td><td>${s.mask===null?m.omitted_states+' less frequent combinations':s.entities.length?s.entities.map(e=>escapeHTML(this.name(e))).join(' + '):'All selected lights off'}</td><td>${m.rows[i].median_dwell_minutes??'—'} min</td></tr>`);
    return `<div class="scroll">${svg}</div><p class="note">Rows are the current lighting combination; columns are the next observed combination. Each supported row sums to 1 before rounding. Counts show the evidence behind it. The ${m.total} transitions come from complete, eligible runs, pooled across solar phases and day types. This updates from the observation archive every five minutes, including before model readiness. These describe lighting changes, not inferred movement between rooms.</p>${this.table(['State','Lights on together','Median observed duration'],rows)}<p class="note">The eight most frequent combinations are shown; Other groups any remaining states. Staying in a state is represented by duration in the semi-Markov model. This uses the model’s empirical transition rule on the latest observations; the fitted execution model catches up on retraining. It does not describe the final schedule after block sampling and limits.</p>`;
  }
  model() {const d=this.data;return this.card('Transition probability matrix',this.matrix())+this.card('Solar association',this.solar())+this.card('Model evidence',this.table(['Metric','Value'],Object.entries(d.model).map(([k,v])=>`<tr><td>${escapeHTML(label(k))}</td><td>${escapeHTML(v)}</td></tr>`)))+this.card('How the model samples',`<div class="two"><div><h3>Joint block bootstrap</h3><p class="muted">Copies contiguous multi-room patterns from eligible history with similar local time, day type and solar elevation.</p></div><div><h3>Sparse semi-Markov fallback</h3><p class="muted">Samples observed joint lighting transitions and dwell times. Unsupported periods produce no invented commands.</p></div></div><p class="note">The provisional baseline copies partial joint blocks and commands only observed devices with the required number of dates. Complete household observations take priority as they accumulate. Readiness is a minimum evidence threshold, not a score for realism or security effectiveness. Solar association above is a descriptive diagnostic, not a model parameter.</p>`);}
  settings() {const d=this.data;return this.card('Settings and safety',`<div class="toolbar">${this.button('enabled',d.enabled?'Disable AOS':'Enable AOS')}${this.button('dry_run',d.dry_run?'Dry run: on':'Dry run: off',false,d.enabled)}${this.button('stop','Stop')}</div><p><a href="/config/integrations/integration/adaptive_occupancy_simulator">Open AOS configuration</a></p><p class="note">Configuration changes reset AOS to disabled and dry run on. Keep only lighting devices in the target selection.</p>`)+this.card('Household interlocks',this.table(['Entity','State'],[...d.persons,d.alarm,...d.legacy].map(e=>`<tr><td>${escapeHTML(e.name)}<br><small>${escapeHTML(e.id)}</small></td><td>${escapeHTML(e.state)}</td></tr>`)))+this.card('Lighting targets',this.table(['Target','State'],d.entities.map(e=>`<tr><td>${escapeHTML(e.name)}<br><small>${escapeHTML(e.id)}</small></td><td>${escapeHTML(e.state)}</td></tr>`)))+this.card('Model and limits',this.table(['Setting','Value'],Object.entries(d.settings).filter(([,v])=>typeof v==='number').map(([k,v])=>`<tr><td>${escapeHTML(label(k))}</td><td>${v}</td></tr>`)));}
  render() {
    if(!this.config)return;
    const view=this.localView||this.config.view||'overview',d=this.data;
    const titles={overview:'Your home, in rhythm',activity:'Live activity',schedule:'Lighting schedules',learning:'Learning your routines',history:'History & exclusions',model:'Model diagnostics',settings:'Settings & safety',preferences:'Lighting preferences',doors:'Door activity',phone:'Phone status'};
    this.shadowRoot.innerHTML=`<style>${styles}</style><main><header><div><div class="eyebrow">Adaptive Occupancy Simulator</div><h1>${titles[view]}</h1><div class="muted">${d?`${escapeHTML(d.timezone)} · Updated ${this.clock(d.now)}`:'Connecting to Home Assistant…'}</div></div>${this.button('refresh','Refresh')}</header>${this.navigation(view)}${this.error?`<div class="error" role="alert">${escapeHTML(this.error)}</div>`:''}${d?.error?`<div class="warn">AOS reports: ${escapeHTML(d.error)}</div>`:''}${d?.preferences?.error?`<div class="warn" role="alert">Saved preferences: ${escapeHTML(d.preferences.error)}</div>`:''}${d?this[view]():'<div class="card empty">Loading AOS data…</div>'}<div class="footer">AOS ${escapeHTML(d?.version||'')} · Local data · Gold: lighting patterns · Blue: time and solar association</div></main>`;
    this.shadowRoot.querySelectorAll('[data-action]').forEach(b=>b.addEventListener('click',()=>this.action(b.dataset.action)));
    this.shadowRoot.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>this.openView(b.dataset.view)));
    this.shadowRoot.querySelectorAll('[data-group]').forEach(b=>b.addEventListener('click',()=>{this.group=b.dataset.group;this.render();}));
    this.shadowRoot.querySelector('[data-range]')?.addEventListener('click',()=>{this.fullDay=!this.fullDay;this.render();});
    this.shadowRoot.querySelector('[data-preview-day]')?.addEventListener('change',e=>{this.offset=Number(e.target.value);this.sample=null;this.render();});
    const slider=this.shadowRoot.querySelector('[data-solar-shift]');
    slider?.addEventListener('input',e=>{this.shift=Number(e.target.value);this.shadowRoot.querySelector('[data-solar-output]').textContent=`${this.shift>=0?'+':''}${this.shift} minutes`;});
    slider?.addEventListener('change',()=>{if((d.model.best_target_days||0)>=2)this.action('resample');});
    this.shadowRoot.querySelectorAll('[data-bias]').forEach(input=>input.addEventListener('input',e=>{this.editLightBias(e.target.dataset.bias,e.target.value);const text=this.biasLabel(this.lightDraft?.values[e.target.dataset.bias]||0);e.target.setAttribute('aria-valuetext',text);e.target.closest('.slider').querySelector('output').textContent=text;this.updatePreferenceEditor('lights');}));
    this.shadowRoot.querySelectorAll('[data-bias-reset]').forEach(b=>b.addEventListener('click',()=>{this.editLightBias(b.dataset.biasReset,0);this.render();}));
    this.shadowRoot.querySelector('[data-door-search]')?.addEventListener('input',e=>{this.doorSearch=e.target.value;this.shadowRoot.querySelector('.door-options').innerHTML=this.doorOptions();this.bindDoorChoices();});
    this.bindDoorChoices();
    this.shadowRoot.querySelectorAll('[data-door-page]').forEach(b=>b.addEventListener('click',()=>{if(!this.acting){this.doorPage+=b.dataset.doorPage==='next'?1:-1;this.render();}}));
    this.shadowRoot.querySelectorAll('[data-phone-field]').forEach(input=>{const path=input.dataset.phoneField==='dashboard_path';input.addEventListener(path?'input':'change',e=>{this.editPhoneField(e.target.dataset.phoneField,path?e.target.value:e.target.checked);this.updatePreferenceEditor('phone');});});
    this.shadowRoot.querySelectorAll('[data-phone-target]').forEach(input=>input.addEventListener('change',e=>{this.editPhoneTarget(e.target.dataset.phoneTarget,e.target.checked);this.updatePreferenceEditor('phone');}));
  }
}
if (!customElements.get('aos-dashboard-card')) customElements.define('aos-dashboard-card', AOSDashboardCard);
window.customCards=window.customCards||[];
window.customCards.push({type:'aos-dashboard-card',name:'AOS visual dashboard',description:'Lighting timelines, historical heatmaps and model evidence from Adaptive Occupancy Simulator.'});
