# Berbel 2018 BLE — Home Assistant custom integration

Native integration for the 2018 smartphone protocol (HOOD_PER). It is designed for Home Assistant OS with a local Bluetooth USB adapter passed through to the HA virtual machine, and uses HA's own Bluetooth discovery plus BlueZ D-Bus and Bleak. It does not use MQTT, an ESP32, a Raspberry Pi bridge or MAC spoofing.

## Installation

This is an unofficial integration for the 2018 BLE smartphone protocol, not the newer Berbel remote-control protocol. A local BlueZ Bluetooth adapter is required; Bluetooth proxies alone cannot register the local GATT service.

### Option 1 — Install via HACS (recommended)

[![Install Berbel 2018 BLE via HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=wagner-ch&repository=ha-berbel-2018-ble&category=integration)

1. Install and configure [HACS](https://www.hacs.xyz/docs/use/) first if needed.
2. Click the button above, open your HA instance, and confirm adding the repository to HACS. Alternatively, in HACS open the three-dot menu → **Custom repositories**, enter `https://github.com/wagner-ch/ha-berbel-2018-ble`, select **Integration**, and add it.
3. Open **Berbel 2018 BLE** in HACS and select **Download**. Choose the latest published, hardware-accepted **stable release**. Do not select the default branch or the old v0.1.0 prerelease. For testing, follow the beta channel instructions below.
4. Restart Home Assistant Core. Continue to configuration below.

No listing in the default HACS catalogue is required. The button opens HACS; the user must confirm the download. For unreleased review branches, use the manual ZIP or branch archive below until the change is merged or an approved release is available.

### Option 2 — Manual installation

1. Download the [source archive of a hardware-accepted release](https://github.com/wagner-ch/ha-berbel-2018-ble/releases) or download the chosen candidate branch archive for testing. Do not use the development branch for routine stable installs.
2. Copy the complete `custom_components/berbel_2018_ble` directory into your HA configuration directory's `custom_components/` folder. This must produce `/config/custom_components/berbel_2018_ble/manifest.json`.
3. Alternatively, download the manual-install ZIP from an approved GitHub release or the [GitHub Actions](https://github.com/wagner-ch/ha-berbel-2018-ble/actions) workflow artifacts (GitHub login may be required). Unzip the outer Actions artifact if applicable, then extract the versioned ZIP into the HA configuration directory. It already contains the `custom_components/berbel_2018_ble/` path.
4. Restart Home Assistant Core.

No extra YAML, Python installation or host-side service is needed. The integration uses the Bleak and dbus-fast libraries supplied by HA's Bluetooth stack.

## Add to my Home Assistant

[![Add Berbel 2018 BLE to my Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=berbel_2018_ble)

1. Close the Berbel Android app and stop any previous test script that connects to the hood.
2. Verify a local USB Bluetooth adapter is available in **Settings → Connectivity → Bluetooth → Adapters** (or **Devices & services → Bluetooth** on older versions).
3. After installing and restarting HA, click the button above or open **Settings → Devices & services → Add integration** and search **Berbel 2018 BLE**.
4. Enter your hood's Bluetooth address and leave adapter as `auto` unless you need to restrict it to a specific local Linux adapter, such as `hci0`.
5. Allow up to a couple of minutes for discovery and initial notifications. Entities remain unavailable until TX and CF are received; the fan also requires a known level. The optional ceiling light appears after a ready session reports its capability (v0.3.0).

The setup button configures an installed integration; it does not install code. If upgrading an existing `berbel_2018_ble` installation, skip this configuration step and keep your existing entry.

## Updates and switching from manual installation to HACS

Back up the working integration directory and HA configuration before updating. For an existing manual installation of v0.2.0 with the same domain, add the repository in HACS, download the package into the existing directory and restart HA. Do **not** delete or recreate the config entry or entities. HACS updates can then be installed through HACS, followed by a Core restart. Check the fan and effect light after upgrading.

### Update directly from Home Assistant

HACS manages updates for the existing repository. No Berbel-specific update entity, token or background downloader is needed.

1. In HA, go to **Settings → Updates**. Install the Berbel update when offered, after reviewing its release notes.
2. If the update has not appeared, open HACS → **Berbel 2018 BLE** → three-dot menu → **Update information** to refresh the GitHub metadata.
3. Use **Redownload** → **Need a different version?** to choose an explicit published release. If you originally downloaded the default branch, choose a release instead. This also lets you roll back to the known-good version.
4. Restart Home Assistant Core after the download. Keep the existing Berbel configuration and entities.

If Berbel is not listed as an installed repository in HACS, first add and download it through HACS using the installation instructions. If the update entity is disabled, enable the HACS-managed update entity for this repository under **Settings → Devices & services → Entities**.

### Beta testing (opt-in)

Stable users do not need to change anything. For beta testing, find the HACS-managed **prerelease** switch for Berbel 2018 BLE in **Settings → Devices & services → Entities** (include disabled entities in the filter). Enable the entity if disabled, then turn the switch **on**. HACS can now consider published prereleases when checking for updates. Alternatively select a specific beta release via **Redownload** → **Need a different version?**.

Refresh repository information, install the desired test version and restart HA. Turn the switch **off** to return to stable-only update checks; if already running a beta, explicitly redownload the desired stable release and restart. Beta versions require supervised hardware validation. See [HACS update instructions](https://www.hacs.dev/docs/use/update/) and [release maintainer workflow](RELEASES.md).

**Release note:** v0.5.0 promotes the owner-accepted v0.5.0b3 lift buttons to stable, retaining the fan, lights and estimated brightness controls of v0.4.0. The lift has no physical position/movement feedback; brightness remains estimated and stopping via Bluetooth cannot be guaranteed on a lost connection. Install the latest published stable release; see [RELEASES.md](RELEASES.md) for publication and beta channels.

For manual updates, replace only the `berbel_2018_ble` component directory with the selected version, keeping the backup outside `custom_components`, and restart HA. Avoid mixing HACS and manual updates. To roll back, reinstall the known-good version (or restore the saved directory) and restart. Never touch the separate newer-hood integration.

## Upgrading from the original 0.1.0 test

The HA domain is now `berbel_2018_ble`: it must match the installed directory, and HA domain names use underscores, not hyphens. The previous test used domain `berbel`. HA treats a domain change as a different integration: existing config entries/entity registry IDs and automations do not migrate automatically. If you installed the original test, back it up and remove **only our old Berbel 2018 test entry and component directory** before configuring the new integration. Do not remove or override an unrelated newer-hood integration using `berbel`. If already using the new domain, keep its config entry. Avoid two simultaneous connections to the same hood.

## Supported functionality (0.4.0)

- One hood, one local adapter, one fan entity (four ordinary levels and power), and separate on/off lights: cooktop, effect/normal, and optional ceiling/ambience.
- Estimated brightness sliders on supported existing lights, relative Dim buttons and a 1–8-second dimming action.
- Lift up, Lift down and Lift stop buttons on lift-equipped hoods (v0.5.0).
- Live TX/CF decoding and downloadable integration diagnostics (including fan level and the cooktop/effect/ceiling state bits).
- Connection retries with backoff, notification-confirmed state and unload cleanup.
- No state change on startup. If turning the light on/off is unnecessary, no command is sent. If a command fails or is unconfirmed, it is **not repeated**; the integration reconnects and reads actual state via fresh notifications.

v0.4.0 adds estimated brightness sliders and relative Dim buttons to the on/off lights of v0.3.0. v0.5.0 adds three lift buttons, accepted by the owner in v0.5.0b3 after supervised BLE validation in v0.5.0b2 (see below). The owner confirmed all v0.2.0 acceptance tests succeeded on the tested hood and reported successful HACS installation for the v0.2.1 packaging work. The owner subsequently reported v0.3.0 fully functional and stable on the tested hood, including the three-light integration. Individual TX captures were not supplied. Normal BLE dimming pulses and physical stop were owner-confirmed on this hood, including an approximately eight-second full sweep. The owner accepted the estimated brightness sliders in v0.4.0b5; no separate trace of each slider test was supplied. Disconnect-stop behavior remains unverified and the owner acknowledged this limitation. See ROADMAP.md B04 for evidence and acceptance. The lift should not be tested unattended. Dimming commands in the decompiled app are start/stop rather than absolute levels; brightness feedback is not established.

## Light control (B03)

| Entity | Function | Capability |
|---|---|---|
| Cooktop light | Kochfeldbeleuchtung | No explicit presence bit in CF; available after initialization, even without dimming support |
| Effect light | Normal/Effektlicht | Existing entity/unique ID preserved; available if CF indicates effect-light support |
| Ceiling light | Deckenbeleuchtung / ambience | Created once per entry load when a ready session reports ceiling-light support; unavailable if the capability is later absent |

All light entities retain confirmed on/off control. v0.4.0 exposes brightness mode only when the corresponding dimmer capability is present. The new cooktop (RX `09`, TX bit 3) and ceiling (RX `0d`, TX bit 19) actions use the existing shared connection and command lock. Each request sends at most one toggle when the current state differs from the target; the corresponding TX bit must confirm the new state. An uncertain write is never repeated automatically.

For hardware acceptance, install the candidate release via HACS (or the candidate ZIP) without deleting the existing config entry, restart HA, and test each light on and off individually. Check that the other lights and fan remain unchanged, repeated on/off requests are no-ops, and the physical remote updates HA. If the light labels or capabilities do not match the actual hood, stop and send diagnostics; do not try unverified commands. See ROADMAP.md for the regression checklist.

## Estimated brightness sliders (v0.4.0; accepted in v0.4.0b5)

The owner confirmed that switching a light off and back on resets it to maximum brightness, with the next dimming direction always down. A remote long press from off only turns the light on; continuing to hold does not begin a ramp. This permits an explicitly **estimated** nine-level model: level 1 at minimum, level 9 at maximum, mapped to HA brightness 1–255. Each supported light uses its existing entity and has its own fractional ramp estimate and next direction. No separate helper entity is needed.

After updating and restarting, turn each already-on light off and back on once. Open the existing light entity’s **More info** dialog to find its standard HA brightness slider when CF indicates a dimmer (for ceiling, presence is the only available flag). No new slider entities are created: the existing fan, three light entities and three Dim buttons are unchanged. Lift-equipped hoods have three additional lift buttons in v0.5.0. The Dim buttons are relative pulse controls, not sliders. A normal turn-on from off resets the estimate to 9/down; specifying brightness from off turns it on, waits for TX confirmation and briefly settles before dimming. Setting a level already estimated is a no-op. If the next direction is wrong, the integration uses a 0.5-second priming pulse, a 0.3-second neutral gap and a second pulse corrected for the first movement. It models automatic reversal at the endpoints. Every pulse is bounded by 8 seconds.

Example using the standard HA light action (replace the entity ID with yours):

```yaml
action: light.turn_on
target:
  entity_id: light.berbel_hood_cooktop_light
data:
  brightness_pct: 50
```

The one-second buttons and relative actions update the same estimate, when known. In the integration's **Configure** options, each light has its own full-range time (8 seconds by default, adjustable between 6 and 8 seconds to stay within the tested pulse limit). Options changes reload the integration. No physical commands are issued automatically by a reload.

**Limitations:**
- Brightness and direction are approximate timer-based estimates, not measured, and the ramp need not be linear. The change in direction after passing an endpoint is modeled, not independently verified. Timing, firmware latency and physical-remote dimming while on can cause drift. There is no way to detect remote-only brightness changes from TX/CF. Off/on resynchronizes the estimate.
- An already-on light discovered after restart/reconnect has unknown brightness. An explicit brightness request is rejected until the user cycles that light off and on. Normal on/off and relative controls still work. No automatic power cycle or assumption of full brightness on reconnect.
- A failed/interrupted pulse invalidates the estimate; uncertain delivery may block further pulses until the owner checks the lamp and reloads. A lost connection can prevent a stop command. Commands serialize; a new dimming request while one is running is rejected, not queued.
- Check **Developer tools → States** or downloaded diagnostics for the modeled level, next direction, and whether the estimate is known. The state is labelled estimated, even if it matches the last requested slider level.

For supervised hardware regression testing, verify all supported lights: off/on reset, 9→7→2 (the latter should reverse then dim), 2→6, 6→9, 9→1, 1→9, repeated identical target, independent lights, relative button followed by slider, and slider from off. Check physical stop after every action, compare approximate brightness, and confirm the fan is unaffected. Test an early off while a normal slider pulse is in progress with the remote at hand; never deliberately disconnect mid-ramp. Recalibrate with off/on if the estimate drifts. Do not use dimming in unattended automations where you cannot intervene if a stop command fails.

## Relative Dim buttons and action (v0.4.0; introduced in v0.4.0b4)

After updating and restarting HA, the hood device exposes **Dim cooktop light**, **Dim effect light** and **Dim ceiling light** buttons as supported by its configuration. Each presses once for a fixed 1-second pulse. Turn the light on first; its button is unavailable when the light is off, capability is missing, the session is not ready or a previous uncertain pulse requires owner recovery. On this owner's ceiling the dimmer works; CF only reports ceiling light presence, so other model behavior is not established.

For longer pulses use **Developer tools → Actions**:

```yaml
action: berbel_2018_ble.dim_light
data:
  light: cooktop
  seconds: 4
```

Allowed lights: `cooktop`, `effect`, `ceiling`. Duration: **1, 2, 3, 4, 5, 6, 7 or 8 seconds**, default 1 when omitted. Each pulse follows the hood's own direction; holding longer can reach a limit and reverse. The duration is a bounded host-side estimate, not a brightness percentage. Since v0.4.0b5 it also updates a previously established brightness estimate, but cannot establish one from an unknown starting point.

**Dimming limitation:** on an unfamiliar hood, start with the one-second buttons and gradually verify longer durations. Keep the physical remote nearby; avoid unattended dimming and never deliberately interrupt Bluetooth during a pulse. A same-light HA off request interrupts the pulse, attempts the paired stop, then issues the ordinary confirmed off if still connected. A lost BLE link may prevent the stop entirely. A busy dimming request is rejected rather than queued, and no automatic retries occur. If dimming continues unexpectedly, use the remote to stop/switch off the light, then reload after checking the lamp. The diagnostics `last_dimming_pulse` records submitted start/stop writes, not physical stop confirmation. The original `test_dimming_pulse` action still accepts 0.5, 1 and 2 seconds.

## Lift control (v0.5.0; accepted in v0.5.0b3)

The hood device exposes three additional buttons when its initialized configuration reports lift support: **Lift up**, **Lift down** and **Lift stop**. These use the same BLE command path as the v0.5.0b2 supervised test action, which the owner successfully tested in both directions. The hood slows automatically approximately 5–10 cm before its calibrated upper or lower endpoint and stops autonomously. Repeated same-direction HA requests are no-ops; opposite-direction requests reverse travel. Stop clears the currently selected direction. There is no software travel timer. The owner reported that the native lift buttons work perfectly in v0.5.0b3; v0.5.0 uses the same implementation.

On a fully equipped hood, v0.5.0 has ten entities (fan, three lights, three Dim buttons, three Lift buttons); v0.6.0b1 adds two post-run entities. **There is no cover slider or motor-motion/position sensor.** TX reports the selected direction, not actual motion; the down selection can remain set after the hood has reached its limit. Stop is available when a known direction is selected and can clear the latch even at an endpoint. Without a selected direction, reserved state, missing capability, disconnected/uninitialized session or uncertain delivery, there is no safe guessed stop command.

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

## Manual post-run (v0.6.0b1 beta)

Two new entities appear on the existing device: **Start post-run** (button) and **Post-run active** (binary sensor). Start an ordinary fan level (1–4), then press the button. The hood's own timer continues operation and turns the fan off; the owner measured approximately 10 minutes at level 1 with the physical remote. No timer is simulated in HA and no fixed duration or remaining time is promised. The button is unavailable when the fan is off, its level is unknown/outside 1–4, post-run is already active or the session is not ready. An already-active request is a no-op. The sensor follows TX whether the timer was activated via HA, the remote or automation, provided the hood reports its flag.

Manual post-run has no separate presence bit in the app-derived CF layout; the automatic post-run setting is not used as a gate. The beta sends only RX 06 with the existing notification confirmation path, pending owner acceptance of BLE activation. No command is sent to change speed, cancel the timer, alter automatic settings or learn a cooktop; no automatic retry after uncertain delivery.

Test fan level 1 first, press Start post-run, confirm active status and physical operation, and wait for the hood to stop by itself. Verify the sensor clears and fan reports off. Repeat at another ordinary speed and check remote-initiated activation. Keep normal remote controls available and verify existing entities work as before. If there is a discrepancy, return debug logs and diagnostics; do not retry an uncertain write.

If Connect 2.0 starts the fan on cooking but fails to enter post-run on cooktop off, download current integration diagnostics (CF `auto_trailing` and `automatic`) and compare normal operation with the Berbel HA integration disabled and Android app closed. The issue's cause is not established; do not send configuration/reset commands to investigate.

## Fan control and regression testing

The fan has four ordinary selectable levels, 25/50/75/100%. Turn-on without an explicit speed uses the last observed ordinary nonzero level (defaults to level 1); a plain turn-on while already running is a no-op. Received level 5 is displayed as 100% with raw `fan_level: 5`, but is not sent by this release. Selecting 100% explicitly requests level 4. Off requests byte 00, accepted on the owner's hood; behavior with other after-run configurations is not established. Power is fan power, not a master switch for the hood.

Keep the hood in view and the lift area clear. Test each speed separately and wait for confirmation. Verify physical changes and TX status; test repeated requests, physical remote feedback, off (including after-run), restart while on/off, and effect light regression. Stop if anything unexpected happens; use the normal physical remote to restore normal operation. Missing or discordant TX causes an error and reconnection without resend. See ROADMAP.md for the full acceptance checklist. No hardware commands are issued automatically on startup or reconnect.

## Debugging

Use the integration entry's three-dot menu → **Enable debug logging**, then reproduce the problem. Disable debug logging to download the logs. The three-dot menu also offers **Download diagnostics**.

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

If dimming continues unexpectedly or a test reports uncertainty, stop testing immediately and use the physical remote to stop dimming or switch off the selected light. Do not repeat commands to recover. A lost link may prevent the paired stop; it will never be retried on reconnect. An uncertain test blocks additional test pulses until the owner checks the lamp and reloads the integration. Do not attempt a deliberate loss-of-link test. No stable release is authorized by a successful software test.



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


## Protocol notes

- Local primary GATT service: `eb0ebe81-7dd6-489c-b0fc-2ede8e9c37fe`. An empty primary service sufficed in the notebook test. It is registered via `org.bluez.GattManager1` on the same adapter selected for the outgoing connection, before connecting. No local advertising.
- Remote 2018 service: same UUID.
- RX (write without response): `00a12d11-2172-4aae-869e-777e169ea742`.
- TX (notify): `69d54653-9e77-440a-8bf7-008f31665cd7`.
- CF (notify): `5028feb8-ff3a-4c41-97f2-44d76d01edd9`.
- Light commands: one-byte `08` (effect, TX bit 9), `09` (cooktop, TX bit 3) and `0d` (ceiling, TX bit 19); the owner accepted v0.3.0 on the tested hood; individual TX captures for cooktop/ceiling were not supplied.
- TX first three bytes are little-endian. Extra bytes are preserved in diagnostics. No commands are sent to config characteristics, including the app's ConNach- workaround.

## Validation

This code targets modern HA Core (Python 3.12+ with config entry runtime_data and shared Bluetooth discovery APIs). The pure protocol, fake-client lifecycle and command behavior can be tested using `python3 -m unittest discover -s tests -v` from the extracted archive root. The owner reports all v0.2.0 tests succeeded on the HAOS VM. v0.2.1 added HACS metadata, repository layout and CI packaging; the owner confirmed installation worked. v0.3.0 adds two light entities and checks for supported capabilities. The owner accepted v0.3.0 on the tested hood. Offline checks do not establish compatibility of future controls or other models.

To build and validate the manual-install ZIP locally from a committed Git checkout, run `python3 scripts/build_package.py`. The output is `dist/berbel_2018_ble-<manifest version>.zip`; it contains only committed integration files, relative to the HA configuration directory. HACS uses the normal repository tree, not this optional ZIP. Versioned releases are only published after approval using the [beta/stable release workflow](RELEASES.md).

HA Bluetooth developer reference: https://contributors.home-assistant.io/core/integrations/bluetooth/

## Related projects

Two other approaches may be useful depending on the hood and its remote:

- [dirkbloessl/berbel-ha](https://github.com/dirkbloessl/berbel-ha) — native Home Assistant integration developed for the Skyline Edge Base. The [HOOD_PER compatibility discussion](https://github.com/dirkbloessl/berbel-ha/issues/2) is relevant to the older smartphone interface.
- [tfohlmeister/berbel-remote](https://github.com/tfohlmeister/berbel-remote) — ESP32-based BLE remote emulator with MQTT integration, including the BFB 5 (model 751A) profile for older hoods. It uses the physical-remote protocol rather than this project's smartphone protocol; check the supported remote profiles.

Thanks to both projects and their contributors for their reverse-engineering work.

## License

[MIT License](LICENSE) — use, modify and redistribute this project's original code, documentation and icon, including commercially, with the copyright and license notice retained. Third-party components retain their own licenses. See [Third-party notices and provenance](THIRD_PARTY_NOTICES.md).
