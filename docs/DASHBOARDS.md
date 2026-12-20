# Install or update the nine-view dashboard

`dashboards/aos.yaml` is the visual dashboard. Its single custom card is bundled with AOS; no additional HACS frontend repository or chart library is required. Household data is fetched locally through an administrator-only Home Assistant WebSocket command. Sign in as a Home Assistant administrator to use these views.

**Upgrading an existing 0.2.x dashboard to 0.3.0:** update AOS, restart HA and refresh the frontend. Existing Overview/Settings views gain buttons for Lighting preferences and Door activity. Keep the existing YAML, or optionally replace it with the updated template for dedicated tabs. Back up any custom layout before replacing it. The remaining setup steps apply to a new dashboard or an upgrade from 0.1.x.

**Upgrading to 0.4.0:** existing Overview/Settings views also gain **Phone status**. Keep your dashboard YAML and open it from either button. Phone updates remain disabled until you select a phone and explicitly save them as enabled. The existing **Live Activity** dashboard view continues to show lighting execution diagnostics; **Phone status** configures the optional display on your phone.

1. Update AOS in HACS and restart Home Assistant.
2. Refresh the browser (or reload the Companion app frontend).
3. For an existing AOS dashboard, open **Edit dashboard → Raw configuration editor** and replace its contents with [the complete dashboard YAML](../dashboards/aos.yaml). For a new dashboard, create an empty dashboard under **Settings → Dashboards**, then paste the same YAML.
4. Save. The card discovers AOS controls through the entity registry, including renamed controls. It does not require hard-coded AOS entity IDs.
5. Open **Learning → Import history** and review the per-entity report. Preview exploration works while you are home and AOS is disabled.

HACS updates integration files; it does not replace previously pasted dashboard configurations. Back up your existing raw configuration if you customized it.

## Frontend resource

In normal storage mode AOS automatically adds or updates this module resource:

`/aos-dashboard/aos-card.js?v=0.4.0`

If the page says **Custom element doesn't exist: aos-dashboard-card**, check **Settings → Dashboards → Resources** (advanced mode may be needed), add the URL above with type **JavaScript module** if missing, then refresh. Avoid duplicate entries for the same path.

For YAML-managed resources, merge this into the existing `lovelace:` configuration:

```yaml
lovelace:
  resources:
    - url: /aos-dashboard/aos-card.js?v=0.4.0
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
| Phone status, reached from Overview/Settings | Optional phone selection, lock-screen content preview, session times and HA notification request diagnostics |

Charts use Home Assistant's configured timezone. They handle 23/25-hour DST days. Narrow screens scroll charts horizontally inside each card. Values and tooltips come from actual retained observations; empty evidence remains empty.

## What the charts mean

### Phone status

1. Update the Home Assistant Companion app on the desired phone and make sure it can reach your Home Assistant server while away. The app must have its notification/Live Activity permissions enabled.
2. In AOS, open **Overview → Phone status** or the corresponding button in Settings.
3. Select up to four individual Companion app notification targets. These are the registered `notify.mobile_app_*` actions; AOS does not use a broadcast notification service. Previously selected but unavailable targets remain visible so you can remove them.
4. Choose **Use this dashboard**, or enter a relative path such as `/dashboard-aos/activity`. Tapping the phone display opens that page on the Home Assistant server that sent it. Full URLs, query strings and fragments are not accepted.
5. Enable phone status and choose **Save phone settings**. Saving while AOS is enabled inside a scheduled lighting period may immediately start a phone display. **Discard edits** restores saved settings. There is no test-send button; the content preview itself sends nothing.

The preview summarizes AOS's current state, how many selected lighting targets HA reports on, any unknown reports and the next **planned** lighting change. Times are shown in HA's configured home timezone, even when the phone is abroad. Dry-run and paused operation are labelled explicitly. A planned action is not confirmation of execution, and a reported on state is not independent proof of physical illumination.

Phone sessions follow the current saved plan. Nearby lighting intervals are grouped with a 90-minute gap threshold; sessions start up to 15 minutes before the first interval and end 10 minutes after the last. Each session is capped at seven hours. An all-off housekeeping block does not start a session for lights already reported off. A long uninterrupted period is not repeatedly restarted to keep an iPhone activity alive. The session ending means its display period ended; it does not assert that every requested light change completed. Lighting execution continues independently.

The display updates when its content changes, with short coalescing and at most one normal update per minute. It has no periodic push heartbeat. AOS reserves at most **100 normal requests per selected phone per UTC day**, retained across reloads; clear requests bypass that AOS limit. This is AOS's own limit, not the Companion service's remaining quota. Other automations share the Companion service's documented per-device quota. A request that reaches HA may still fail or be delayed downstream.

Stopping AOS, either resident returning, disabling phone status, removing a phone, reaching the session end or unloading requests dismissal using the same notification tag. A request already transmitted cannot be recalled, and an offline phone may retain a stale display. **Last request** and **HA completed** describe local service execution, not phone receipt or display acknowledgement. Some Companion service errors are logged without being raised to AOS; consult HA's mobile-app logs and the phone's notification settings if the panel reports completion but nothing appears.

**Platform details:** the documented feature requires a compatible Companion app with iOS 17.2+ or Android 16+; current Home Assistant Core support begins at 2026.7. iPhone Live Activities have a limited lifetime and push budgets, so AOS uses bounded sessions and event-driven updates. Android's promoted Live Update appearance depends on OS/app support, notification settings and the device. A GrapheneOS phone still needs working Companion push delivery or an appropriately configured persistent connection. AOS cannot inspect these phone-side settings.

Updates request quiet delivery. An initial start may still alert, and phone/OS policy can delay or suppress updates. The optional **Countdown** uses the phone's local timer rather than repeated pushes; on iPhone it can replace the status message, so it is off by default. Turning it off restores the richer text summary. Notifications contain the summary and the next light's friendly name, not the full schedule, resident identities or door journal. Treat the phone's lock-screen visibility settings as you would for other household notifications.

References: [Companion Live Activities / Live Updates](https://companion.home-assistant.io/docs/notifications/live-activities/), [notification quotas and delivery](https://companion.home-assistant.io/docs/notifications/notification-details/), and [Companion local push](https://companion.home-assistant.io/docs/notifications/notification-local/).

To place this view in a custom dashboard tab, use the bundled card with `view: phone`. The standard dashboard's Overview/Settings buttons already provide access.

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
