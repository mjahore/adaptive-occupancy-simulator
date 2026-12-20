# Migrate existing vacation lighting

AOS replaces occupancy-simulation lighting, while your existing scripts continue to manage the alarm, HVAC, locks, notifications and other household behavior. Keep a backup of those scripts and automations before migration.

## Configure and learn

1. Install AOS and select your real person entities, alarm panel and individual interior lights in the native configuration form. The public repository contains no household-specific defaults.
2. Select **every legacy vacation lighting automation** as a historical sentinel. The selection starts empty because entity IDs differ between installations. Do not skip this step when migrating an existing system.
3. Keep AOS disabled and dry run on while occupied. Review Learning and History after the Recorder import. Historical sentinel on-periods and unknown states are rejected. Add explicit exclusion periods for other known artificial lighting history.
4. Retain the old automation entities so their history remains available. AOS's compact archive grows from retained Recorder history and future local observations; it cannot recover already-purged data.

## Retire legacy lighting controllers

Inspect every scheduler that enables or randomizes the old lighting automations, including their called scripts. Disable lighting-only schedulers and remove only the lighting branches from mixed-purpose automations. Preserve their unrelated household actions.

Disable each legacy vacation automation using `automation.turn_off` with `stop_actions: true`. Independently launched scripts may continue after their caller is stopped; cancel any detached lighting-only scripts separately. Leave the old automations disabled rather than deleting them during validation.

## Integrate with existing scripts

Add the enable action from `examples/turn_on_away_mode.yaml` to your existing Away Mode script where the legacy vacation lighting was enabled. Add the stop action from `examples/turn_off_away_mode.yaml` at the beginning of your existing return/disable script. The example files are minimal UI script bodies, not complete replacements for your household orchestration.

Preserve the existing trigger conditions, timing, security actions, HVAC actions, automation toggles and notifications. Confirm the actual AOS switch entity ID; HA may append a suffix after a name collision. If an unavailable AOS action must not block remaining household actions, set `continue_on_error: true` on that action.

AOS independently cancels future light commands when any configured person becomes home. It does not wait for the return script, and it never changes lights as part of cancellation. AOS only reads the alarm; your existing lifecycle must put the alarm in the configured away state for simulation to run.

## Validate and authorize live output

With a ready model and residents actually away, enable AOS while dry run remains on. Review intended calls, room patterns and timing. Confirm that a real resident arrival cancels AOS without changing lights. Check unknown-state interlocks and manual override handling using an isolated test setup or supervised household testing.

Stop AOS before switching dry run off. Re-enable only when ready for supervised live use. Any configuration change returns the integration to disabled/dry run. See `VERIFICATION.md` for the full acceptance checklist and limits.

## Roll back

Stop AOS first; current light states remain unchanged. Restore your backed-up script bodies and legacy scheduler behavior. Let the original away lifecycle re-enable the old lighting at the next intended activation. Keep AOS disabled or remove it. Do not run the old vacation controller and AOS live at the same time.

## Upgrade from 0.1.x to 0.2.0

No further away/return script changes are required if you already completed the migration above. Keep legacy automation entities present and off so historical guards remain meaningful. Do not delete their exclusions to increase the training count.

Update through HACS and restart HA. The archive schema upgrades automatically, preserving complete history and exclusions. Use Import history to recover known-device evidence from retained intervals previously rejected as `light_unknown`; imported history and current live sampling now support partial masks. `legacy_unknown` remains excluded. Existing configuration and live/dry-run authorization are preserved when configuration is unchanged; updating does not itself enable AOS.

Replace your pasted dashboard configuration with the new `dashboards/aos.yaml`, then refresh the frontend. The old built-in-card layout is available as `dashboards/aos-classic.yaml`, with the regenerate button reference corrected. See [dashboard instructions](DASHBOARDS.md). If reverting to 0.1.x, also restore the pre-upgrade AOS storage backup: the older archive reader does not understand the added columns. Do not restore or delete Recorder's database for this purpose.

## Upgrade from 0.3.0 to 0.4.0

This update adds optional phone Live Activities / Live Updates. It preserves the learning archive, configuration fingerprint, current plan/cursor, live/dry-run authorization, lighting preferences and door journal. Phone status is disabled initially, with no selected phone. No retraining, history reset, Recorder change or away/return script edit is needed.

1. Update to **v0.4.0** in HACS and restart Home Assistant.
2. Refresh the browser or Companion app frontend. Storage-mode resource registration updates automatically. YAML-managed resources should use `/aos-dashboard/aos-card.js?v=0.4.0`.
3. Open **Phone status** from Overview or Settings. Existing dashboard YAML works; no new top-level tab is required.
4. With a compatible, connected Companion app, select the desired phone and choose **Use this dashboard**. Leave Countdown off for the full text summary, or enable it after reviewing the iPhone display tradeoff.
5. Enable and save phone status when ready. During a scheduled lighting period this may start the display immediately. Review the request diagnostics and the actual phone. A completed HA request does not prove receipt or display.

Include the new optional `.storage/adaptive_occupancy_simulator.phone.<entry_id>` file in backups. It tracks AOS request limits and outstanding cleanup, separately from lighting execution and Recorder. See [phone setup and limits](DASHBOARDS.md#phone-status).

To roll back to 0.3.0, disable phone status first to request dismissal, then install 0.3.0 in HACS and restart. The older release ignores the optional phone ledger and settings; the learning archive, existing plan, lighting preferences and door journal remain compatible. If you added a dedicated `view: phone` card, remove it or restore the prior dashboard layout. An offline phone may require manual dismissal of a stale display. Existing 0.3.0 dashboard views continue to work.

## Upgrade from 0.2.x to 0.3.0

This update adds optional lighting preferences and door logging. It preserves the archive, configuration fingerprint, current plan/cursor and enable/dry-run authorization. Zero is the default for every slider, and the initial door selection is empty. There is no reset, reimport or required change to away/return scripts.

1. Update Adaptive Occupancy Simulator to **v0.3.0** in HACS and restart Home Assistant.
2. Refresh the browser or Companion app frontend. Storage-mode resource registration updates automatically. YAML-managed resources should use `/aos-dashboard/aos-card.js?v=0.3.0`.
3. Open **Lighting preferences** or **Door activity** from Overview/Settings. Existing 0.2.x dashboard YAML works. For dedicated top-level tabs, optionally replace the raw configuration with `dashboards/aos.yaml`, preserving any custom layout first.
4. Save slider adjustments, then inspect **Schedule → Resample preview**. The saved execution plan retains the values used when it was generated. **Replace saved plan** applies new preferences to today's plan explicitly; future daily plans use saved values automatically.
5. In Door activity, select your contacts/garage covers and choose **Save monitored doors**. New open/close reports are logged while AOS is enabled, including dry run. Review the panel's current state and events; it does not issue door commands.

The new `.storage/adaptive_occupancy_simulator.preferences.<entry_id>` and `.storage/adaptive_occupancy_simulator.doors.<entry_id>` files should be included with the existing AOS files in backups. No changes to Recorder configuration are needed. Learning and the observed transition matrix continue to reflect actual history.

To roll back to 0.2.1, stop AOS, select 0.2.1 in HACS and restart. The archive and existing plan remain readable; the optional new stores are ignored by 0.2.1. Remove the two new views from pasted YAML or restore the prior dashboard YAML because the older card does not recognize them. A plan already generated using a bias remains that saved plan until regeneration; older versions generate subsequent plans at baseline.

## Upgrade from 0.2.0 to 0.2.1

This is an execution reliability update. The learning model, archive schema, configuration fingerprint and saved-plan format are unchanged. Existing training data and settings are preserved; there is no need to remove/re-add AOS, reset learning or change your away/return scripts.

1. Update Adaptive Occupancy Simulator to **v0.2.1** in HACS, then restart Home Assistant.
2. Refresh the browser or reload the Companion app frontend to load the versioned card. Existing 0.2.0 dashboard YAML works unchanged. Storage-mode resources update automatically; YAML-managed resources should use `/aos-dashboard/aos-card.js?v=0.2.1`.
3. Open **Live Activity**. Requested/reported state, attempts, confirmations, errors and cooldowns are visible per selected device. Gold bars remain planned activity, with recent confirmations shown as points.
4. Check the existing enable/dry-run settings before your next trip. Updating preserves authorization and does not itself enable AOS. At home, the independent resident interlock keeps simulation disabled. The existing Away Mode script can enable it when you leave.

Execution counters and current-intention diagnostics begin fresh after reload; the bounded activity log persists. As before, the scheduler resumes with future plan events and does not immediately replay lighting events missed during the restart. Do not regenerate or retrain solely to apply this fix. To roll back this patch release, stop AOS, select 0.2.0 in HACS and restart; the storage format is compatible.
