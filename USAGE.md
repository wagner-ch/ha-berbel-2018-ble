# Using and troubleshooting Berbel 2018 BLE

[Back to installation and features](README.md). For protocol evidence, see [PROTOCOL.md](PROTOCOL.md); for release management, see [RELEASES.md](RELEASES.md).

## Updates and switching from manual installation to HACS

Back up the working integration directory and HA configuration before updating. For an existing manual installation of v0.2.0 with the same domain, add the repository in HACS, download the package into the existing directory and restart HA. Do **not** delete or recreate the config entry or entities. HACS updates can then be installed through HACS, followed by a Core restart. Check the fan and effect light after upgrading.

### Update directly from Home Assistant

HACS manages updates for the existing repository. No Berbel-specific update entity, token or background downloader is needed.

1. In HA, go to **Settings → Updates**. Install the Berbel update when offered, after reviewing its release notes.
2. If the update has not appeared, open HACS → **Berbel 2018 BLE** → three-dot menu → **Update information** to refresh the GitHub metadata.
3. Use **Redownload** → **Need a different version?** to choose an explicit published release. If you originally downloaded the default branch, choose a published release instead. B07 HACS metadata hides the default-branch choice. This also lets you roll back to the known-good version.
4. Restart Home Assistant Core after the download. Keep the existing Berbel configuration and entities.

If Berbel is not listed as an installed repository in HACS, first add and download it through HACS using the installation instructions. If the update entity is disabled, enable the HACS-managed update entity for this repository under **Settings → Devices & services → Entities**.

### Beta testing (opt-in)

Stable users do not need to change anything. For beta testing, find the HACS-managed **prerelease** switch for Berbel 2018 BLE in **Settings → Devices & services → Entities** (include disabled entities in the filter). Enable the entity if disabled, then turn the switch **on**. HACS can now consider published prereleases when checking for updates. Alternatively select a specific beta release via **Redownload** → **Need a different version?**.

Refresh repository information, install the desired test version and restart HA. Turn the switch **off** to return to stable-only update checks; if already running a beta, explicitly redownload the desired stable release and restart. Beta versions require supervised hardware validation. See [HACS update instructions](https://www.hacs.dev/docs/use/update/) and [release maintainer workflow](RELEASES.md).

For manual updates, replace only the `berbel_2018_ble` component directory with the selected version, keeping the backup outside `custom_components`, and restart HA. Avoid mixing HACS and manual updates. To roll back, reinstall the known-good version (or restore the saved directory) and restart. Never touch the separate newer-hood integration.

## Upgrading from the original 0.1.0 test

The HA domain is now `berbel_2018_ble`: it must match the installed directory, and HA domain names use underscores, not hyphens. The previous test used domain `berbel`. HA treats a domain change as a different integration: existing config entries/entity registry IDs and automations do not migrate automatically. If you installed the original test, back it up and remove **only our old Berbel 2018 test entry and component directory** before configuring the new integration. Do not remove or override an unrelated newer-hood integration using `berbel`. If already using the new domain, keep its config entry. Avoid two simultaneous connections to the same hood.

## Light control (B03)

| Entity | Function | Capability |
|---|---|---|
| Cooktop light | Kochfeldbeleuchtung | No explicit presence bit in CF; available after initialization, even without dimming support |
| Effect light | Normal/Effektlicht | Existing entity/unique ID preserved; available if CF indicates effect-light support |
| Ceiling light | Deckenbeleuchtung / ambience | Created once per entry load when a ready session reports ceiling-light support; unavailable if the capability is later absent |

All light entities retain confirmed on/off control. v0.4.0 exposes brightness mode only when the corresponding dimmer capability is present. The new cooktop (RX `09`, TX bit 3) and ceiling (RX `0d`, TX bit 19) actions use the existing shared connection and command lock. Each request sends at most one toggle when the current state differs from the target; the corresponding TX bit must confirm the new state. An uncertain write is never repeated automatically.

For hardware acceptance, install the candidate release via HACS (or the candidate ZIP) without deleting the existing config entry, restart HA, and test each light on and off individually. Check that the other lights and fan remain unchanged, repeated on/off requests are no-ops, and the physical remote updates HA. If the light labels or capabilities do not match the actual hood, stop and send diagnostics; do not try unverified commands. See the [release-readiness checklist](RELEASE_READINESS.md#owner-acceptance-checklist) for upgrade regression.

## Estimated brightness sliders (v0.4.0; accepted in v0.4.0b5)

The owner confirmed that switching a light off and back on resets it to maximum brightness, with the next dimming direction always down. A remote long press from off only turns the light on; continuing to hold does not begin a ramp. This permits an explicitly **estimated** nine-level model: level 1 at minimum, level 9 at maximum, mapped to HA brightness 1–255. Each supported light uses its existing entity and has its own fractional ramp estimate and next direction. No separate helper entity is needed.

After updating and restarting, turn each already-on light off and back on once. Open the existing light entity’s **More info** dialog to find its standard HA brightness slider when CF indicates a dimmer (for ceiling, presence is the only available flag). No new slider entities are created: the existing light entities provide the brightness controls. Lift-equipped hoods have three lift buttons since v0.5.0. The former one-second Dim buttons were removed in v1.0.0b2; the duration-based action remains available. A normal turn-on from off resets the estimate to 9/down; specifying brightness from off turns it on, waits for TX confirmation and briefly settles before dimming. Setting a level already estimated is a no-op. If the next direction is wrong, the integration uses a 0.5-second priming pulse, a 0.3-second neutral gap and a second pulse corrected for the first movement. It models automatic reversal at the endpoints. Every pulse is bounded by 8 seconds.

Example using the standard HA light action (replace the entity ID with yours):

```yaml
action: light.turn_on
target:
  entity_id: light.berbel_hood_cooktop_light
data:
  brightness_pct: 50
```

The relative dimming action updates the same estimate, when known. In the integration's **Configure** options, each light has its own full-range time (8 seconds by default, adjustable between 6 and 8 seconds to stay within the tested pulse limit). Options changes reload the integration. No physical commands are issued automatically by a reload.

**Limitations:**
- Brightness and direction are approximate timer-based estimates, not measured, and the ramp need not be linear. The change in direction after passing an endpoint is modeled, not independently verified. Timing, firmware latency and physical-remote dimming while on can cause drift. There is no way to detect remote-only brightness changes from TX/CF. Off/on resynchronizes the estimate.
- An already-on light discovered after restart/reconnect has unknown brightness. An explicit brightness request is rejected until the user cycles that light off and on. Normal on/off and relative controls still work. No automatic power cycle or assumption of full brightness on reconnect.
- A failed/interrupted pulse invalidates the estimate; uncertain delivery may block further pulses until the owner checks the lamp and reloads. A lost connection can prevent a stop command. Commands serialize; a new dimming request while one is running is rejected, not queued.
- Check **Developer tools → States** or downloaded diagnostics for the modeled level, next direction, and whether the estimate is known. The state is labelled estimated, even if it matches the last requested slider level.

For supervised hardware regression testing, verify all supported lights: off/on reset, 9→7→2 (the latter should reverse then dim), 2→6, 6→9, 9→1, 1→9, repeated identical target, independent lights, relative action followed by slider, and slider from off. Check physical stop after every action, compare approximate brightness, and confirm the fan is unaffected. Test an early off while a normal slider pulse is in progress with the remote at hand; never deliberately disconnect mid-ramp. Recalibrate with off/on if the estimate drifts. Do not use dimming in unattended automations where you cannot intervene if a stop command fails.

## Relative dimming action (introduced in v0.4.0b4)

From v1.0.0b2, the three fixed one-second Dim buttons are retired. During setup, the integration removes their exact legacy entity-registry entries for this config entry, even if renamed or disabled. The other nine entities on a fully equipped hood keep their unique IDs. Do not remove or reconfigure the integration. Dashboards or automations that previously referred to one of the removed buttons must use a supported control instead; they are not rewritten automatically. If rolling back to v0.6.0, the old buttons can be created again, but check their actual entity IDs before reusing references.

Turn the chosen light on before requesting a relative pulse. The action requires a ready session, the light's dimming capability and no uncertain pulse recovery block. On this owner's ceiling the dimmer works; CF only reports ceiling light presence, so other model behavior is not established.

Use **Developer tools → Actions**:

```yaml
action: berbel_2018_ble.dim_light
data:
  light: cooktop
  seconds: 4
```

Allowed lights: `cooktop`, `effect`, `ceiling`. Duration: **1, 2, 3, 4, 5, 6, 7 or 8 seconds**, default 1 when omitted. Each pulse follows the hood's own direction; holding longer can reach a limit and reverse. The duration is a bounded host-side estimate, not a brightness percentage. Since v0.4.0b5 it also updates a previously established brightness estimate, but cannot establish one from an unknown starting point.

**Dimming limitation:** on an unfamiliar hood, start with a one-second action and gradually verify longer durations. Keep the physical remote nearby; avoid unattended dimming and never deliberately interrupt Bluetooth during a pulse. A same-light HA off request interrupts the pulse, attempts the paired stop, then issues the ordinary confirmed off if still connected. A lost BLE link may prevent the stop entirely. A busy dimming request is rejected rather than queued, and no automatic retries occur. If dimming continues unexpectedly, use the remote to stop/switch off the light, then reload after checking the lamp. The diagnostics `last_dimming_pulse` records submitted start/stop writes, not physical stop confirmation. The original `test_dimming_pulse` action still accepts 0.5, 1 and 2 seconds.

## Lift control (v0.5.0; accepted in v0.5.0b3)

The hood device exposes three additional buttons when its initialized configuration reports lift support: **Lift up**, **Lift down** and **Lift stop**. These use the same BLE command path as the v0.5.0b2 supervised test action, which the owner successfully tested in both directions. The hood slows automatically approximately 5–10 cm before its calibrated upper or lower endpoint and stops autonomously. Repeated same-direction HA requests are no-ops; opposite-direction requests reverse travel. Stop clears the currently selected direction. There is no software travel timer. The owner reported that the native lift buttons work perfectly in v0.5.0b3; v0.5.0 uses the same implementation.

On a fully equipped hood, v1.0.0b2 has nine entities, including the three Lift buttons and two post-run entities (v0.6.0 and v1.0.0b1 had twelve). **There is no cover slider or motor-motion/position sensor.** TX reports the selected direction, not actual motion; the down selection can remain set after the hood has reached its limit. Stop is available when a known direction is selected and can clear the latch even at an endpoint. Without a selected direction, reserved state, missing capability, disconnected/uninitialized session or uncertain delivery, there is no safe guessed stop command.

Keep the hood in view, travel area clear and physical remote at hand. **Do not automate lift movements or rely on HA as an emergency stop.** A busy request is rejected instead of queued, and a lost link can prevent stop. If a command fails or the hood behaves unexpectedly, use the physical remote as needed, check the hood and reload before testing again. No automatic movement, stop or resend is issued at startup, reconnect or unload.

### Supervised hardware regression checklist

1. Install the release or candidate and restart Home Assistant. The three Lift buttons should appear on a hood with lift support, without changing its existing entities.
2. Start from the top with neither direction selected. Press Lift down and then Lift stop during travel; verify physical stop. Repeat for upward travel.
3. Verify opposite-direction reversal and no change on repeated same-direction requests. Verify normal endpoint slowdown/stop and selection clearing at the endpoint.
4. Check that the physical remote updates the selection and Stop availability when TX changes. Test reload while the hood is stationary: no movement should start. Check the existing lights and fan.
5. Supply observations and debug logs if anything differs. Never deliberately disconnect while the lift is moving or obstruct it.

The original admin-only test action remains available for supervised diagnostics in **Developer tools → Actions**:

```yaml
action: berbel_2018_ble.test_lift_command
data:
  command: down
  supervised: true
```

Allowed commands: `up`, `down`, `stop`. The action and buttons share all command checks and recovery behavior. Matching TX confirms direction selection only, not physical movement or stop.

## Manual post-run (v0.6.0; accepted in v0.6.0b1)

Two new entities appear on the existing device: **Start post-run** (button) and **Post-run active** (binary sensor). Start an ordinary fan level (1–4), then press the button. The hood's own timer continues operation and turns the fan off; the owner measured approximately 10 minutes at level 1 with the physical remote. No timer is simulated in HA and no fixed duration or remaining time is promised. The button is unavailable when the fan is off, its level is unknown/outside 1–4, post-run is already active or the session is not ready. An already-active request is a no-op. The sensor follows TX whether the timer was activated via HA, the remote or automation, provided the hood reports its flag.

Manual post-run has no separate presence bit in the app-derived CF layout; the automatic post-run setting is not used as a gate. The integration sends only RX 06 for manual activation with the existing notification confirmation path. The owner confirmed in v0.6.0b1 that HA activation illuminates the post-run indicator on the physical remote and remote activation updates the HA sensor. Stable v0.6.0 retains the accepted implementation. No command is sent to change speed, cancel the timer, alter automatic settings or learn a cooktop; no automatic retry after uncertain delivery.

Test fan level 1 first, press Start post-run, confirm active status and physical operation, and wait for the hood to stop by itself. Verify the sensor clears and fan reports off. Repeat at another ordinary speed and check remote-initiated activation. Keep normal remote controls available and verify existing entities work as before. If there is a discrepancy, return debug logs and diagnostics; do not retry an uncertain write.

If Connect 2.0 starts the fan on cooking but fails to enter post-run on cooktop off, download current integration diagnostics (CF `auto_trailing` and `automatic`) and compare normal operation with the Berbel HA integration disabled and Android app closed. The issue's cause is not established; do not send configuration/reset commands to investigate.

## Fan control and regression testing

The fan has four ordinary selectable levels, 25/50/75/100%. Turn-on without an explicit speed uses the last observed ordinary nonzero level (defaults to level 1); a plain turn-on while already running is a no-op. Received level 5 is displayed as 100% with raw `fan_level: 5`, but is not sent by this release. Selecting 100% explicitly requests level 4. Off requests byte 00, accepted on the owner's hood; behavior with other after-run configurations is not established. Power is fan power, not a master switch for the hood.

Keep the hood in view and the lift area clear. Test each speed separately and wait for confirmation. Verify physical changes and TX status; test repeated requests, physical remote feedback, off (including after-run), restart while on/off, and effect light regression. Stop if anything unexpected happens; use the normal physical remote to restore normal operation. Missing or discordant TX causes an error and reconnection without resend. See ROADMAP.md for the full acceptance checklist. No hardware commands are issued automatically on startup or reconnect.

## Debugging

Use the integration entry's three-dot menu → **Enable debug logging**, then reproduce the problem. Disable debug logging to download the logs. The three-dot menu also offers **Download diagnostics**. Before sharing either file, remove MAC addresses (including BlueZ paths), host details, private timestamps or other identifying information. The integration redacts common spellings of the configured hood MAC from the diagnostic last-error field, but debug logs and raw BLE payloads are not guaranteed anonymized.

### Dimming feedback capture (introduced in v0.4.0b2)

This is an experimental, manually triggered diagnostic, not dimming control. Nothing is probed on startup or reconnect. Turn on the light you intend to test using the physical remote, then in **Developer tools → Actions** use YAML mode and perform:

```yaml
action: berbel_2018_ble.capture_dimming_diagnostics
data: {}
```

The action requires an administrator and one initialized hood. It starts a background capture on the existing local BLE connection for 60 seconds. It subscribes to notifications and reads the two unidentified 2018 characteristics approximately every two seconds (subject to command-lock availability and BLE operation timeouts). Subscriptions configure the BLE notification descriptors; no characteristic values, hood control commands or configuration commands are written. Normal TX/CF handling and light/fan services remain in place.

During the capture, wait a few seconds, hold and release the selected light's physical dimmer button, pause at least three seconds at the resulting brightness, repeat in the opposite direction, and try the normal off/on transition. Record which light and approximate times/observed brightness. Stop if anything unexpected happens. Use one capture per light so the results can be correlated.

After about 70 seconds, open the integration's menu and **Download diagnostics**. The `dimming_capture` object includes UTC timestamps, initial TX/CF snapshots, raw TX/CF notifications, raw unknown-characteristic reads/notifications, and error counts. It keeps at most 512 events, each with at most 512 payload bytes (original length and dropped-event count are included). Download before starting the next capture: the latest capture replaces the previous one, and reload/restart clears it. Review opaque payloads for private data before sharing.

Unsubscribing is attempted automatically at the deadline or when the session ends. If diagnostic cleanup fails while connected, the capture reports `cleanup_failed` and another capture requires a reload or a fresh normal BLE session. If the hood disconnects or either characteristic is unsupported, the result records the interruption/error without automatic probe retry. The ordinary on/off and fan controls are unchanged. No brightness value is inferred.

### Original supervised dimming pulse test (introduced in v0.4.0b3)

The three 60-second physical-remote captures found no brightness feedback. This legacy test action exercises the original app's source-derived relative start/stop commands, independently of the b5 estimated brightness slider. **Do not automate this experimental action.** Keep the hood in view and the original remote available. Do not deliberately disconnect or reload during a pulse.

With the integration ready, turn on the chosen light normally and ensure no diagnostic capture or other command is running. Enable integration debug logging. In **Developer tools → Actions → YAML mode**, perform:

```yaml
action: berbel_2018_ble.test_dimming_pulse
data:
  light: cooktop
  seconds: 0.5
  supervised: true
```

Allowed lights: `cooktop`, `effect`, `ceiling`. Allowed durations: 0.5, 1 or 2 seconds. This is a host-side deadline from the initial write attempt, not a guaranteed physical ramp duration. The hood chooses direction. A single paired stop write is attempted within a bounded cleanup timeout; no feedback confirms actual stop.

For each light:
1. Start with a visible, already-on light and a 0.5-second pulse. Watch for a brightness change and confirm the ramp physically stops. Wait several seconds to confirm it stays stopped.
2. Only if the prior pulse stopped, try a 1-second pulse, then optionally a 2-second pulse. Record the observed direction, delay, amount of change and whether it changes direction on the next pulse. Keep other light/fan states unchanged.
3. Download diagnostics (latest `last_dimming_test` result; replaced by the next started test) and the debug log. `writes_submitted_unconfirmed` means both BLE writes returned, **not** that the light actually stopped.

If dimming continues unexpectedly or a test reports uncertainty, stop testing immediately and use the physical remote to stop dimming or switch off the selected light. Do not repeat commands to recover. A lost link may prevent the paired stop; it will never be retried on reconnect. An uncertain test blocks additional test pulses until the owner checks the lamp and reloads the integration. Do not attempt a deliberate loss-of-link test. Software tests alone do not establish hardware acceptance.

Or add to `configuration.yaml` (merge into any existing logger section):

```yaml
logger:
  default: info
  logs:
    custom_components.berbel_2018_ble: debug
```

Look for:

```
Local Berbel GATT service registered on /org/bluez/hci0
Berbel initialized: TX=0b 80 08 00 CF=bf 01 00
Writing Berbel effect toggle 08
Berbel TX: 0b 82 08 00
```

These payloads are examples from the notebook test, not fixed expected values.

- **waiting_for_local_advertisement**: HA has not discovered a connectable native BlueZ device matching this MAC/adapter. Verify the USB adapter and address and close other clients. Do not select HOOD_EXT or Hood BLE by name alone.
- **registering_local_gatt**: BlueZ rejected or timed out registering a local service. Inspect the error (especially D-Bus access permissions or missing GattManager1).
- **connecting**: BLE link/service discovery failed or timed out.
- **waiting_for_notifications**: local service registered and BLE connected, but the hood did not send the initial state/config. This is the key initialization failure; no device command will be sent.
- **fan level / light toggle command unconfirmed**: the command was attempted, but no matching TX state was received. The integration will reconnect without automatically repeating the command.
- **ready**: both TX and CF received. Test actual control.

If setup fails, send the downloaded diagnostics and debug log. Remove the integration or disable it before using another BLE client. Reloading or removing it disconnects the BLE link and unregisters its local GATT service; it does not switch the hood or its lights off.
