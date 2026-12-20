# Configuration and actions

Household and model settings are available through the integration's Configure/options dialog. Optional per-light preferences, monitored doors and phone status are saved in the visual dashboard. There is one AOS instance per Home Assistant installation. AOS deliberately does not replace your existing Away Mode trigger.

## Household selection

| Setting | Default | Meaning |
|---|---|---|
| Residents | Must select | Every selected person is an independent safety interlock |
| Alarm | Must select | Read-only Canary entity; customize for your installation |
| Lights and lighting switches | Must select | 1–48 individual `light.*` or `switch.*` entities connected to lighting; on/off only |
| Legacy automations | Must select any existing vacation lighting automations | Every selected sentinel must be known and off for learning or simulation |
| Allowed away states | `armed_away` | Simulation requires one of these states |
| Allowed home states | `disarmed`, `armed_home`, `armed_night` | Learning requires one of these states |

Home and away alarm sets must be disjoint. Unknown, unavailable, arming, disarming, pending and triggered cannot authorize learning or simulation. A named person zone such as `work` counts as away; missing and unavailable entities do not. One resident home plus another unknown stops simulation but does not permit learning.

Select only switches or smart plugs that power lights, not appliances. AOS's own control switches are excluded even if renamed. Scenes, scripts, fans and other entity domains are not supported as lighting targets.

Do not select light groups that overlap selected individual lights, or both a switch and a light wrapper controlling the same physical circuit. AOS cannot reliably infer physical group membership or duplicate circuits across integrations. Keep exterior security lighting under its existing controller unless you explicitly intend to migrate it.

Removing a legacy sentinel explicitly removes that guard from subsequent imports. Keep your legacy entities present and disabled through migration; missing historical states are excluded, not assumed off. Enabled-state history is a conservative vacation marker, not a record of when each automation actually issued a light command. If an automation was enabled all year, its entire retained history is excluded.

## Adding lighting switches

Update to AOS 0.1.2 or newer in HACS and restart Home Assistant. Open **Settings → Devices & services → Adaptive Occupancy Simulator → Configure**, then add the desired `switch.*` entities under **Lights and lighting switches to simulate**. Complete the remaining settings and save. Existing light-only selections remain supported, and the away/return scripts require no changes for this update.

Changing the ordered selection clears incompatible joint-state training frames and the daily plan, resets AOS to disabled with dry run on, and imports retained Recorder history for the new selection. Previously purged history cannot be recovered. Review Learning and the preview before explicitly enabling again; newly selected switches with missing history remain unsupported until they have enough evidence; known neighbors can form a provisional baseline. Ensure Recorder records these switches. Existing historical legacy exclusions continue to apply.

Both domains use the same on/off history, model and safeguards. AOS calls `light.turn_on/off` for lights and `switch.turn_on/off` for switches. All limits count selected entities, not bulbs: a lighting relay powering several lamps counts as one target. Returning home cancels pending commands for both types without changing their current states.

## Learning and model limits

| Setting | Default | Allowed range |
|---|---:|---:|
| AOS retention days | 365 | 7–730 |
| Recorder import lookback days | 10 | 1–365 |
| Minimum eligible days | 7 | 2–90 |
| Bootstrap block minutes | 60 | 15–180 |
| Bootstrap probability | 0.80 | 0–1 |
| Minimum command dwell minutes | 10 | 5–60 |
| Maximum continuous simulated on minutes | 180 | 15–720 |
| Maximum simultaneous lighting targets | 8 | 1–48 |
| Manual override pause minutes | 60 | 5–1440 |
| Joint timing jitter seconds | 45 | 0–120 |

The sample interval is five minutes. Block length is rounded down to a whole number of samples. Minimum eligible days counts local dates with complete joint observations, or independently per target for the provisional baseline. It does not guarantee full days of coverage. Unknown lights withhold only their own observations; unknown people, alarm or legacy sentinels still block the whole interval. Always review the resulting plan: a readiness flag alone does not establish that every time of day has representative history.

The maximum-on runtime timer applies to AOS ON requests that may have reached a device and are still owned. It starts before transmission and does not restart on retries. It remains subject to occupancy, alarm and manual override interlocks; it never forces a light off after someone returns or while the alarm/presence is uncertain. A temporarily unavailable light may remain on beyond the limit. On recovery, AOS can attempt its overdue off command if every interlock permits it.

Outside on/off, brightness, color or effect changes pause that device and release AOS's maximum-on ownership. Telemetry attributes and recovery from unknown/unavailable do not create an override. HA action context and parent context distinguish AOS commands from other changes. For integrations that drop context, matching reports within a bounded request window count as feedback unless they identify a user. Contextless physical changes matching an outstanding request cannot always be distinguished. Concurrent limits count observed on states plus AOS requests awaiting state acknowledgement. AOS does not turn off unrelated manually lit rooms to enforce a cap.

## Dashboard preferences

The **Lighting Preferences** view provides per-target sliders from −1.0 to +1.0, with 0.0 neutral. **Door Activity** provides explicit sensor selection and a bounded journal. **Phone status** selects Companion app notification targets and the dashboard link for an optional phone display. All three use Save/Discard and administrator permissions. These preferences are separate from Configure/options: saving them does not reset lighting authorization, learning or the current plan. Adjustments are associated with entity IDs, so reordering lights does not move a preference to another target; newly selected targets start at zero.

Sliders reweight eligible observed patterns rather than creating events. Changes apply to new previews and future generated daily plans; use the existing Regenerate/Replace saved plan action to replace today's plan. Door monitoring observes selected contact/cover reports only while AOS is enabled, including dry run. See [dashboard instructions and semantics](DASHBOARDS.md).

Phone status defaults to disabled, with no selected phones, dashboard path `/lovelace`, and countdown off. Select at most four individual `notify.mobile_app_*` actions. Enabling and saving during an eligible schedule period can send an initial notification; the preview alone sends nothing. Phone preference saves never start lighting or authorize live mode. A malformed optional phone setting falls back to disabled without discarding valid light biases or door selections. See [phone setup](DASHBOARDS.md#phone-status) for platform requirements, session timing, limits and diagnostics.

## Device delivery and recovery

These execution defaults require no new configuration: up to four simultaneous service calls, a 30-second service timeout, a 15-second reported-state confirmation window, two retries after 5 and 15 seconds, a 15-minute device cooldown after three failed attempts, and reconciliation every 30 seconds. The confirmation wait also applies after a service error because the device may have changed state before its acknowledgement failed.

A failed device does not stop other devices or replace the generated schedule. Reconciliation only pursues a still-current, previously consumed plan action. A newer opposite action cancels the old retry and its cooldown. An unavailable target waits for recovery; a capacity or dwell restriction waits for that restriction to clear. An arrival, Stop, unsafe presence/alarm/legacy input or plan regeneration cancels pending delivery. No missed ON actions are replayed after restarting or resuming.

In Live Activity, `confirmed` means HA reports the requested on/off state. `called` only means a service handler completed. AOS cannot independently verify illumination, and a physical command already transmitted cannot be recalled.

## Reading more retained history

The default Recorder import lookback is ten days. AOS's 365-day archive retention controls how long AOS keeps collected observations; it does not automatically request a year from Recorder. If Recorder actually retains older on/off states, increase **Recorder import lookback days** in Configure, complete the options flow, then import. Configuration changes reset AOS to disabled/dry run and clear the daily plan. Increasing lookback cannot reconstruct purged states, and long-term numeric statistics are not a replacement for on/off history. [Recorder documentation](https://www.home-assistant.io/integrations/recorder/) explains its retention and filters.

The **Learning → Recorder import** table identifies unknown intervals and missing chunks for every selected entity. An `off` light is valid training evidence. A missing, `unknown` or `unavailable` light withholds only its own data. `legacy_unknown` remains quarantined: a disabled automation now does not establish that it was disabled in the past. Keep legacy sentinels and explicit vacation exclusions during migration.

## Entities

Expected IDs use the prefix `adaptive_occupancy_simulator`; HA may append a suffix on collision or preserve a user rename.

| Entity | Purpose |
|---|---|
| `switch.adaptive_occupancy_simulator` | Explicit Away Mode intent |
| `switch.adaptive_occupancy_simulator_dry_run` | Persistent dry-run control, on initially |
| `binary_sensor.adaptive_occupancy_simulator_safe_to_simulate` | All runtime gates including enable/model readiness pass |
| `binary_sensor.adaptive_occupancy_simulator_model_ready` | Minimum training evidence reached |
| Status, Next action, Schedule sensors | Execution and bounded upcoming plan |
| Learning, History, Model sensors | Data provenance and model evidence |
| Activity sensor | Last 25 decisions, override expirations and aggregate execution counters |
| Stop, Import history, Retrain, Regenerate preview, Clear overrides buttons | Native maintenance actions |

The native schedule sensor previews at most 40 future commands; the visual dashboard reads the full current daily plan. Activity keeps 100 recent decisions internally, with 25 in sensor attributes and 50 displayed by the visual card; it is not an unlimited audit log. The learning sensor reports `learning_partial` when known devices can learn despite an unknown neighbor. Model eligible-day counts still represent complete joint history; the visual Learning view adds usable dates per device.

## Actions

The actions `adaptive_occupancy_simulator.stop`, `import_history`, `retrain`, `regenerate`, and `clear_overrides` take no parameters. They are also available as buttons. Import history is limited to the configured lookback and cannot recover purged Recorder records. Retrain rebuilds the model without rerolling an already-generated daily plan; use Regenerate to replace the plan explicitly.

To exclude an additional known vacation or contaminated interval:

```yaml
action: adaptive_occupancy_simulator.exclude_period
data:
  start: "2026-10-01T00:00:00-04:00"
  end: "2026-10-07T00:00:00-04:00"
  reason: "Legacy vacation lighting before migration"
```

Start is inclusive, end exclusive, and timezone offsets are required. Every overlapping five-minute frame is excluded. This action stops AOS, clears the schedule, and retrains. Re-enable explicitly afterward. Exclusions intentionally have no UI delete action; removing a mistaken exclusion currently requires a backed-up, offline archive correction or rebuilding the archive.

## Data and removal

AOS stores its model's source observations and interval exclusions in `/config/.storage/adaptive_occupancy_simulator_<entry_id>.sqlite`. Mode, cursor and recent decisions use HA Store at `/config/.storage/adaptive_occupancy_simulator.<entry_id>`. The immutable daily schedule uses a separate `adaptive_occupancy_simulator.plan.<entry_id>` HA Store file so consuming an action does not rewrite the entire plan. Dashboard preferences and the latest 500 door reports use `adaptive_occupancy_simulator.preferences.<entry_id>` and `adaptive_occupancy_simulator.doors.<entry_id>` in the same directory. Optional phone request counts and outstanding dismissal tracking use `adaptive_occupancy_simulator.phone.<entry_id>`. Include all six files, where present, in backups. The sparse fitted tables are reconstructed from retained observations at startup; no information necessary to rebuild the model is lost.

Changing ordered lights, people, alarm mapping, legacy sentinels or location invalidates incompatible training frames. Changing integration Configure/options settings invalidates the daily plan and resets disabled/dry run; dashboard preferences do not. Retention deletions reuse SQLite pages but do not necessarily shrink the file immediately.

To remove: disable phone status and stop AOS, restore the scripts as described in Migration, remove its integration entry, remove the custom component through HACS or the filesystem, and restart. Archive files are retained for recovery; remove the six AOS-specific storage files only after stopping HA and keeping a backup. Never remove `home-assistant_v2.db`.
