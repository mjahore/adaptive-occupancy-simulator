# Install or update the nine-view dashboard

`dashboards/aos.yaml` is the visual dashboard. Its single custom card is bundled with AOS; no additional HACS frontend repository or chart library is required. Household data is fetched locally through an administrator-only Home Assistant WebSocket command. Sign in as a Home Assistant administrator to use these views.

**Upgrading an existing 0.2.x dashboard to 0.3.0:** update AOS, restart HA and refresh the frontend. Existing Overview/Settings views gain buttons for Lighting preferences and Door activity. Keep the existing YAML, or optionally replace it with the updated template for dedicated tabs. Back up any custom layout before replacing it. The remaining setup steps apply to a new dashboard or an upgrade from 0.1.x.

1. Update AOS in HACS and restart Home Assistant.
2. Refresh the browser (or reload the Companion app frontend).
3. For an existing AOS dashboard, open **Edit dashboard → Raw configuration editor** and replace its contents with [the complete dashboard YAML](../dashboards/aos.yaml). For a new dashboard, create an empty dashboard under **Settings → Dashboards**, then paste the same YAML.
4. Save. The card discovers AOS controls through the entity registry, including renamed controls. It does not require hard-coded AOS entity IDs.
5. Open **Learning → Import history** and review the per-entity report. Preview exploration works while you are home and AOS is disabled.

HACS updates integration files; it does not replace previously pasted dashboard configurations. Back up your existing raw configuration if you customized it.

## Frontend resource

In normal storage mode AOS automatically adds or updates this module resource:

`/aos-dashboard/aos-card.js?v=0.3.0`

If the page says **Custom element doesn't exist: aos-dashboard-card**, check **Settings → Dashboards → Resources** (advanced mode may be needed), add the URL above with type **JavaScript module** if missing, then refresh. Avoid duplicate entries for the same path.

For YAML-managed resources, merge this into the existing `lovelace:` configuration:

```yaml
lovelace:
  resources:
    - url: /aos-dashboard/aos-card.js?v=0.3.0
      type: module
```

A file-managed dashboard may also use:

```yaml
lovelace:
  dashboards:
    aos-dashboard:
      mode: yaml
      title: AOS
      icon: mdi:home-lightbulb
      show_in_sidebar: true
      filename: dashboards/aos.yaml
```

Copy the dashboard file into `/config/dashboards/aos.yaml`. Merge these examples under one `lovelace:` key, preserving other resources and dashboards.

## Views

| View | Contents |
|---|---|
| Overview | Native controls, readiness, execution health, today's gold timeline, hourly heatmap, solar bars |
| Live Activity | Requested/reported device state, confirmations, retries, errors, cooldowns, recent decisions, overrides and Stop |
| Schedule | Full saved plan with recent confirmation points, execution health, current-time/sun markers, tomorrow's provisional preview and synthetic-day explorer |
| Learning | All/weekday/weekend heatmaps, per-device usable dates, import diagnostics, coverage, complete observed on durations |
| History & Exclusions | Per-entity missing history, archived reason counts and explicit exclusions |
| Model Diagnostics | Observed transition probability matrix, counts, dwell durations, solar association and model evidence |
| Settings & Safety | Configured residents, alarm, sentinels, devices, limits and native settings link |
| Lighting Preferences | Per-light probability adjustments, saved/current-plan values, Save/Discard and baseline reset |
| Door Activity | Contact selection, current reported door states, and a paginated open/close journal |

Charts use Home Assistant's configured timezone. They handle 23/25-hour DST days. Narrow screens scroll charts horizontally inside each card. Values and tooltips come from actual retained observations; empty evidence remains empty.

## What the charts mean

### Lighting preferences

Each configured light or lighting switch has a slider from **−1.0 to +1.0** in steps of 0.1. **0.0** follows its learned baseline. Positive values favor learned patterns containing that light; negative values reduce their weight. The numbers are relative preferences, not percentage-point changes or guaranteed on/off choices. Even the endpoints remain stochastic when multiple supported alternatives exist.

Move sliders and choose **Save preferences**. Per-light reset and **Set all to baseline** edit the draft; save to apply them. **Discard edits** reloads saved settings. Normal dashboard refreshes preserve unsaved edits. A stale dashboard cannot overwrite settings changed elsewhere: discard/reload after a conflict, then make the intended edits again.

Saved values affect newly sampled previews and future generated daily plans. They do not reroll today's plan, retrain the model, alter history, enable AOS or change dry-run mode. The view shows both saved values and values used for the current plan. Use **Schedule → Resample preview** to explore; **Replace saved plan** is the separate, explicit action to apply changes to today's actual schedule. Preview warnings identify samples generated with older preferences, including a save that finished while a preview was being calculated.

A bias reweights supported historical blocks and semi-Markov successors. A light with little history, no matching alternatives, strong overlap with other lights or a binding concurrent-light limit may change little. There is no fabricated evidence, independent coin flip or mandatory ON/OFF event. At all-zero preferences the same random seed reproduces pre-feature sampling. The observed transition matrix remains a description of actual history, independent of the sliders.

### Door activity

Open **Door activity**, select the desired contacts, and choose **Save monitored doors**. The picker offers binary sensors with door, garage-door, opening or window device classes, and door/garage/gate covers. It retains previously selected unavailable entities. Select one entity per physical door to avoid duplicate reports. Up to 48 entities may be selected; the initial selection is empty.

The panel displays current reported states and the latest **500** open/close events, newest first, in pages of 50. Timestamps use HA's timezone and include seconds. Each row identifies the door, its new reported state and whether AOS was in dry run. The journal persists after AOS stops, after deselecting a sensor, and across normal reloads/restarts.

Recording follows the AOS **enable switch**: it includes dry runs and periods when lighting is paused by an interlock or insufficient history. Disabled AOS records nothing; either resident's return disables AOS as before. Selecting a sensor or enabling AOS records its current state as a baseline, without creating an event. Repeated/attribute-only reports and recovery from unknown/unavailable do not invent open/close events. Covers retain their last stable state through opening/closing and log the new terminal state when reported.

Monitoring never calls door, lock or cover services, changes presence, sends notifications or adds door data to model training. It is a journal of sensor reports; it cannot identify a person or recover events that occurred while AOS was off or HA was unavailable. Short changes only appear if HA receives them. The bounded journal is kept in a separate local Store, with coalesced writes, rather than copied into Recorder sensor attributes or downloaded diagnostics. A visible warning reports optional-storage failures without stopping lighting execution.

### Schedules and learning charts

**Saved plan:** gold bars are desired on periods, capped at the maximum-on limit. Faded bars are elapsed planned time, not confirmed execution. Interlocks, unavailable devices and manual overrides can skip commands. Green points identify recent confirmations of HA's reported state: filled for on, hollow for off. These points come from the bounded activity log; they are not continuous measured on periods or independent proof of physical illumination. The display includes the full day, beyond the native sensor's 40-action preview. Choose Show full day for morning activity.

**Execution health and Live Activity:** a service attempt is counted when AOS sends an on/off request. `called` means the handler returned; `confirmed` means HA reports the requested state. A device can be waiting for a report, in retry backoff, unavailable, waiting for dwell/capacity, in manual override, confirmed, or in cooldown. After three failed attempts it gets a 15-minute cooldown while other devices continue. An opposite scheduled action supersedes the old intention and cooldown. AOS only retries while the intention is current and all interlocks permit it. Stopped/expired devices have no active requested target even if a previous error/cooldown is still shown.

Counters show attempts, confirmations, retries, exhausted failure bursts and recoveries since this runtime loaded; they are not lifetime totals or unique-device counts. Current per-device diagnostics refresh independently of the five-minute historical chart cache. Native Activity sensor attributes keep aggregate counters rather than the full device table, and downloaded diagnostics omit device IDs/error text from the execution summary. Execution counters reset on reload; the existing bounded activity log persists.

**Tomorrow and synthetic days:** these are read-only model samples. Resampling and shifting solar conditioning never replace the saved plan, change authorization or call lights. Preview uses at least two observed dates per target; actual plans still use the configured minimum (default seven). The solar slider shifts conditioning and displayed preview markers by up to two hours; it does not change the real sunset or training data. Selecting a different day clears the sample until you resample. Tomorrow's eventual saved plan can differ. Dinner, bedtime and movement between rooms are not inferred.

**Replace saved plan:** this separate, confirmed control calls the real regenerate button. It changes the plan used by AOS. Use the explorer for experimentation.

**Hourly heatmaps:** each cell is the observed on fraction for that device and hour. Known devices in qualified partial frames count independently; unknown is never treated as off. Hatching means no evidence. A tooltip gives the numerator and denominator. Weekday/weekend filters change the sample pool. Repeated autumn DST hours share a civil-hour bin.

**Transition matrix:** rows are the current joint lighting combination, columns the next observed combination. It displays the semi-Markov model's pooled transition counts from complete, uncensored eligible runs. Rows with evidence sum to one before rounding; rows without outgoing evidence show dashes. The eight most frequent combinations are named, with remaining combinations grouped as Other so probability mass is retained. The legend identifies lights on together and median observed dwell time. Time staying in a combination is represented by duration rather than five-minute self-transitions; Other-to-Other can be nonzero because it groups different combinations. This is lighting-state evidence, not person movement or the final hybrid scheduler's probabilities. Partial frames do not invent complete joint states for this matrix.

**Solar bars:** the difference in nighttime and daytime on fractions, in percentage points, averaged over dates with at least 15 eligible minutes in each group. Night is below −6° solar elevation and day above 6°; twilight is omitted. Approximate 95% intervals use 400 whole-day bootstrap draws after at least seven paired dates. This descriptive association includes daily routines and is not a causal sunlight sensitivity estimate or calibrated confidence score. Serial dependence across dates and small samples limit the intervals.

**Import report:** the configured lookback is distinct from archive retention. Unknown five-minute intervals and chunks without records are listed for each selected entity. Counts can overlap and describe the latest scan, while archived reason counts describe stored frames. Complete joint days and per-device baseline dates are deliberately separate. Reports reset on reload until the next import.

## Classic dashboard and the missing regenerate button

[dashboards/aos-classic.yaml](../dashboards/aos-classic.yaml) preserves the original built-in-card dashboard. Its expected regenerate ID is corrected to `button.adaptive_occupancy_simulator_regenerate_preview`. If Home Assistant renamed or suffixed an entity, update the classic dashboard's references. The new visual dashboard resolves control IDs automatically.

Native sensors and controls remain available without opening the visual card. Unlike classic history graphs, visual historical charts use AOS's archive and do not depend on retaining AOS sensor attributes in Recorder.

The transition matrix refreshes from the latest archived complete observations on a five-minute cache cycle, even before model readiness. It uses the same uncensored-run rule as model fitting; it can include newer evidence than the currently fitted execution model, which updates on daily or explicit retraining. Missing or partial joint states are never invented to fill the matrix.
