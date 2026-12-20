# Verification and known limitations

The integration targets **Home Assistant Core 2026.7.2 / Python 3.14.6**. The 0.4.0 suite uses those exact installed versions in a Linux development environment, including all earlier reliability regressions; earlier 0.2.0 validation also used macOS ARM64. It does not establish that the physical Raspberry Pi, Canary integration, household lights, hosted Home Assistant frontend or phone presentation have passed acceptance testing.

## Automated verification

The test suite exercises actual Home Assistant Core objects, native config and options flows, entity platforms, storage, event dispatch, service calls, template rendering and SQLite Recorder. Light, switch and phone notification services are simulated; no real household device is contacted and no phone notification is sent.

Covered behavior includes:

- Default disabled/dry run state; live-mode changes rejected while enabled; failed persistence cannot authorize live mode.
- Every configured resident independently cancels pending work on return, without cleanup commands; stale callbacks and a return during storage persistence cannot dispatch a new light action.
- Unknown/unavailable residents, unsafe alarm states and legacy-enabled states prevent simulation.
- Manual overrides, own-action context recognition, concurrent caps including unacknowledged commands, and a runtime maximum-on timer after the daily plan ends.
- Transient, persistent, generic integration and silent service failures are isolated by device, with bounded retry, confirmation, cooldown and recovery; unload cleanup is idempotent. Storage/invariant failures still suspend output.
- Delayed reports, reported success despite a handler exception, service timeout, bounded global service concurrency, capacity changes during storage, and scheduler progress while another device is slow.
- Return/unsafe/stop cancellation during delivery/backoff; opposite-goal supersession and expiry; late context-preserving/contextless replies; no false override on telemetry or reconnection; maximum-on OFF never reconciles back to ON.
- Active-run timer rearming does not silently consume due actions; startup/resumption still does not replay missed actions.
- Native installation, duplicate-entry prevention, options reload and platform unload against HA 2026.7.2.
- Mixed light/switch selection and domain-correct dispatch, dry-run switch commands, mixed-target return cancellation, switch overrides and maximum-on timers, and shared concurrent limits. AOS's own controls are rejected even when renamed.
- A committed real SQLite Recorder event read through the selected history API; chunked adapter calls use the verified flags and preserve five-minute boundary continuity.
- Historical unknown-start states, short contaminated intervals, old AOS sessions, explicit exclusions, retention and changed light-order invalidation.
- Deterministic joint-block sampling, sparse semi-Markov transitions, censored gaps, cold-start refusal and output limits.
- Both DST day lengths with unique UTC slots.
- Seven classic dashboard views and real installed entity references, including the corrected regenerate button; script schema validation and migration examples.
- Per-device partial masks, brief outages, guard contamination within partial intervals, per-target evidence thresholds, unknown-command suppression and archive upgrade provenance.
- Actual HTTP serving, Lovelace resource registration across reload, registry-based renamed controls and authenticated administrator/non-administrator WebSocket requests; invalid exploration inputs rejected.
- Per-device heatmap denominators, censored durations, paired-day solar intervals, full saved-plan timelines, DST and read-only previews with no schedule/service side effects.
- Transition matrix count normalization, bounded Other aggregation, blank unsupported rows, and automatic archive updates before model readiness without refitting the execution model.
- Fresh execution diagnostics despite cached history, aggregate-only diagnostic exports, actual card rendering of error detail with HTML escaping, and confirmation points restricted to the saved plan.
- Exact pre-feature seeded trajectories at zero bias; positive/negative sampling shifts in bootstrap, semi-Markov and partial models; bounded weights, deterministic seeds and unchanged learned data, eligibility, unknown masks, readiness and limits.
- Persistent preferences associated with entity IDs, neutral defaults, stale revision protection, strict value validation, actual swallowed filesystem errors, old-plan upgrade compatibility and edits during background generation or unload.
- Real authenticated preference writes restricted to administrators; saves never enable AOS lighting, change dry run or reroll a plan. Lighting/door preference saves do not call devices. Card tests exercise slider events, draft persistence, Save/Discard, conflicts, rollback/load-warning recovery, stale-response handling, navigation and HTML escaping.
- Actual door/cover state events during enabled dry-run and safety-paused operation; no events while disabled/after return, no invented initial/reconnection events, preserved moving-cover baselines, queued-event filtering and no lighting/training effects.
- The latest 500 door events across real Store reload; failed and overlapping writes, shutdown FINAL_WRITE, and a deliberately blocked filesystem worker proving unload cannot overwrite newer events with an older journal.
- Phone preference opt-in, validation, persistence, legacy-file defaults and malformed optional settings without losing valid light preferences or door selection. Authenticated administrator updates include phone preferences; stale and non-administrator writes remain rejected.
- Fake per-phone actions registered against HA's actual notify schema; stable tags/titles, compact status, relative links, quiet-update flags and safe countdown payloads. Opening the panel or preview does not send a notification.
- Phone update coalescing, semantic deduplication, throttling, unavailable services, exceptions/timeouts and lighting progress while a phone request is slow. Both residents, explicit stop and opt-out request dismissal without a later normal update.
- Fixed schedule windows, OFF-only housekeeping suppression, autonomous end timers and seven-hour exhaustion across reload. Daily budgets persist and clear requests bypass them; a reservation crossing UTC midnight cannot send against yesterday's budget.
- Durable reservation failure, stop during persistence, ordered update/clear, reselecting a phone while old clears drain, uncertain changed-content recovery, active-tag reload recovery and bounded diagnostic/cleanup ledgers. An actual Core shutdown while an atomic filesystem write is blocked proves the worker drains before final cleanup; malformed optional timestamps cannot break the dashboard.
- Phone UI input handlers, max-four selection, unavailable saved targets, path validation, load-warning recovery and independent light/door/phone drafts through successive saves, conflicts and stale responses. Request timestamps and schedule timestamps both use the HA home timezone.

`TEST_RESULTS.txt` records the final test/lint run. Dependency deprecation warnings are reported without treating them as integration failures. Tests shorten real timeout/backoff durations rather than waiting minutes; service behavior is simulated against actual Core services/events. The HTTP fixture supplies loopback source-IP discovery for restricted environments while exercising the real HTTP server, authenticated WebSocket API and SQLite Recorder. Hosted tests, HACS validation and hassfest are also configured; consult [GitHub Actions](https://github.com/mjahore/adaptive-occupancy-simulator/actions) for each commit's result.

## Visual verification

The actual bundled card was rendered in a local browser using synthetic observations produced by the real analytics/model backend. The fixture is labelled example data and connects to no household device. Overview, schedule sampling, filters, matrix, learning/report, activity, history and settings were inspected; narrow-screen chart scrolling was checked. This is component rendering validation, not full end-to-end acceptance in the user's HAOS dashboard. Actual Core HTTP/resource/WebSocket integration is separately exercised by automated tests.

For 0.3.0, the two added views are exercised through JavaScript card rendering and input-listener tests, including preference saves, sensor selection and 50-row journal pagination. The nine-view YAML retains all seven existing views. These tests do not establish visual acceptance in the household's browser/theme.

For 0.4.0, phone preview/settings use the same bundled card and authenticated data path. Physical iPhone Dynamic Island/Lock Screen rendering, Android promoted Live Update presentation, notification permissions and connectivity require checking on the selected phone. Local service completion is deliberately not treated as a phone acknowledgement.

## API verification sources

Pinned source and the installed package take precedence over current documentation for this target:

| API or fact | Verified source |
|---|---|
| Core version and Python minimum | [Core 2026.7.2 constants](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/const.py) and [project metadata](https://github.com/home-assistant/core/blob/2026.7.2/pyproject.toml) |
| Recorder history entry point and arguments | [Pinned history implementation](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/components/recorder/history/__init__.py) |
| Recorder instance access | [Pinned Recorder helper](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/helpers/recorder.py) |
| Recorder executor | [Pinned Recorder core](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/components/recorder/core.py) |
| State subscriptions and cancellable UTC timers | [Pinned event helpers](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/helpers/event.py) |
| Native config/options flow and runtime data | [Pinned config entries](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/config_entries.py), exercised by lifecycle tests |
| Mixed-domain entity picker and own-control exclusion | [Pinned selector](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/helpers/selector.py) and [entity registry](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/helpers/entity_registry.py), inspected locally and exercised by options tests |
| Switch on/off states and actions | [Official switch documentation](https://www.home-assistant.io/integrations/switch/), domain dispatch exercised on the target Core |
| Static card resource | [Async static path API](https://developers.home-assistant.io/blog/2024/06/18/async_register_static_paths/) and installed Core 2026.7.2 HTTP source, exercised over HTTP |
| Lovelace resource collection | Installed Core 2026.7.2 `components/lovelace/resources.py`, including load/create/update, exercised in integration lifecycle tests |
| Card contract | [Official custom card documentation](https://developers.home-assistant.io/docs/frontend/custom-ui/custom-card/); component rendering and JavaScript syntax checked locally |
| Authenticated dashboard command | Installed Core 2026.7.2 WebSocket API decorators/schema, tested with actual admin/non-admin authentication |
| Store and entity APIs | [Pinned storage helper](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/helpers/storage.py), exercised by persistence/platform tests |
| Per-phone notification schema and dispatch | Installed Core 2026.7.2 `components/notify/const.py`, `components/mobile_app/notify.py` and `components/mobile_app/live_activity/`; payload tests use real Core service registration |
| Live Activity / Live Update payload and platform limits | [Official Companion documentation](https://companion.home-assistant.io/docs/notifications/live-activities/) |
| Notification quota and remote-delivery limitations | [Official notification details](https://companion.home-assistant.io/docs/notifications/notification-details/) and [local push](https://companion.home-assistant.io/docs/notifications/notification-local/) |
| Astral dependency and HA coordinates | [Pinned project dependencies](https://github.com/home-assistant/core/blob/2026.7.2/pyproject.toml), [pinned sun helpers](https://github.com/home-assistant/core/blob/2026.7.2/homeassistant/helpers/sun.py) |
| Recorder defaults and SQLite behavior | [Official Recorder documentation](https://www.home-assistant.io/integrations/recorder/) |
| Python target release | [Python 3.14.6 release](https://www.python.org/downloads/release/python-3146/) |
| Repository layout and brand metadata | [HACS integration requirements](https://www.hacs.xyz/docs/publish/integration/), [publishing requirements](https://www.hacs.xyz/docs/publish/start/) |

The historical `recorder/history/modern.py` path is absent in 2026.7.2; AOS uses `recorder.history` instead. Current developer pages can describe APIs introduced after this target, so their latest examples are not assumed compatible. Recorder history and Lovelace resource collections are internal HA APIs and may require adaptation for future Core releases.

## Resource benchmark

`BENCHMARK.json` and `tools/benchmark.py` report a synthetic year of 105,120 frames for 32 lights. On the available ARM64 Mac with Python 3.14.6 and allocation tracing enabled: fitting took about **2.72 seconds**, one-day planning **2.46 seconds**, and peak traced Python allocations **36.9 MiB**. This excludes the HA process, Recorder workload, filesystem effects and device service latency. It is not a Pi 4 performance measurement. Use the script to compare on representative development hardware; do not install development tools into HAOS merely to reproduce it.

The schedule file is written once per plan generation; consumed cursors and mode changes use a separate small Store record. Archive transactions and model computation run in executors. High-frequency entity attribute history can still make Recorder imports expensive despite selected-entity daily chunks.

## Household acceptance checklist

1. With AOS installed and disabled, confirm native entity IDs and Canary's observed state mapping. Leave dry run on.
2. Confirm historical legacy on-periods and unknown periods are excluded. Review any gaps and retain at least the configured eligible-day count. Default ten-day Recorder retention may offer too little clean evidence initially.
3. Audit every legacy lighting scheduler and any detached scripts before enabling live use.
4. Check the dashboard in the actual HA frontend, including mobile layout and actual entity-name collisions. For the new panels, save a light preference and inspect a new preview; select a door and verify reported open/close events during enabled dry run. Local component rendering and actual Core resource/API integration are tested separately.
5. While genuinely away, enable dry-run AOS through the revised lifecycle and confirm plausible upcoming times/rooms, all interlocks, and no real AOS light calls.
6. Verify that either resident's real arrival stops AOS without changing lights. The independent interlock must work even if the alarm/HVAC return sequence fails.
7. Review an outside light change/automation conflict and its override pause. Check Live Activity for requested/reported state, confirmations, retries and cooldowns, particularly for integrations that discard action context.
8. During controlled away testing, verify reload persistence, no replay of missed actions, and normal behavior when entities reconnect. Check CPU, memory, storage and responsiveness on the Pi.
9. Stop AOS, explicitly turn dry run off, and enable it again only when ready for supervised live testing.

## Deliberate limitations

- This is lighting-pattern simulation, not a proven burglary deterrent or a security-system replacement. No effectiveness percentage is claimed.
- On/off only for `light.*` and lighting `switch.*` entities; no brightness, color temperature, color, transitions, curtains, media players, scenes, scripts or physical occupancy sensors. Five-minute sampling misses shorter light activity.
- Sparse or seasonally unrepresentative data can yield empty or repetitive schedules. Day counting does not guarantee full-day coverage. Unknown/absent device history is excluded per device in the baseline; complete joint training still requires every target known. Guard uncertainty excludes the entire interval. History is never fabricated.
- Solar conditioning uses elevation plus local time and day type. There is no separate learned sunset-offset regression, holiday calendar or weather dependence. Semi-Markov fallback may pool across solar/day contexts and truncates empirical dwell at planning-block boundaries.
- Model constraints and manual overrides alter the sampled distribution. No held-out statistical calibration or household realism study has been performed.
- Lighting preferences tilt existing alternatives; they are not calibrated probability changes and cannot add evidence for an unobserved routine. A slider's effect can be limited by correlated lights, insufficient alternatives or binding limits.
- Door activity is a bounded journal of HA reports while AOS is enabled, not an alarm or a record of identities. It cannot recover missed events or changes while disabled. Dry-run entries are actual sensor reports, not simulated doors.
- Phone status is an optional schedule-period display with bounded update sessions, not an always-current monitor or alarm. Core service completion does not establish receipt or display. Some remote errors are only logged by the Companion handler; an offline phone or OS policy can leave stale content. Initial starts may alert, iPhone activities expire, and Android promotion depends on the OS/app/settings. No physical phone delivery was tested by this suite.
- Physical commands already dispatched cannot be recalled. Stop, return, unsafe inputs and unloading never restore or turn off lights. This takes priority over maximum-on cleanup.
- An unavailable device or competing automation can prevent a desired state despite retries. Confirmation means HA's entity report, which may itself be optimistic; AOS cannot verify physical illumination. Contextless physical changes matching an outstanding request can be indistinguishable from device feedback during its bounded response window. Contextless replies arriving outside that window can still cause conservative manual overrides.
- Retention cannot recover purged Recorder data. Legacy automations with missing history reduce usable evidence; always-enabled legacy automations exclude their entire enabled period.
- Daily model fitting does not reroll an existing plan automatically. Use Regenerate explicitly; new local days generate new plans. Startup imports retained history, while daily collection primarily uses AOS's own sampler.
- Single household instance, up to 48 individual lights and lighting switches in total, English strings, and bounded native-sensor/activity previews. The visual timeline reads the full saved plan; the matrix displays eight frequent states plus Other. Explicit exclusions have no deletion UI in this release.
- Pi 4/HAOS operation, actual Canary and lighting-device behavior, and the installed household dashboard still require target-household acceptance.

The transition matrix is an empirical lighting-state diagnostic that can update before model readiness. It is not a room-movement estimator or a calibrated forecast. Solar bootstrap intervals are approximate and do not establish causality. Preview sampling may show an empty day despite meeting the minimum date count when no matching blocks exist.
