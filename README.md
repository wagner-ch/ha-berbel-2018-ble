# Berbel 2018 BLE — Home Assistant integration

Control a Berbel range hood using its **2018 Bluetooth Low Energy smartphone protocol (HOOD_PER)**, directly from Home Assistant. No cloud, MQTT, ESP32, external bridge or MAC spoofing required.

> **Device compatibility:** Developed and hardware-tested on the original **Berbel Skyline Edge ceiling-lift hood**, identified by the owner as the white model with large front and rear LED effect-light panels ([reference product listing](https://www.architonic.com/en/p/berbel-ceiling-lift-hood-skyline-edge-1231734)). It advertises as HOOD_PER and has three lights and a lift. Tested on HAOS with a passed-through USB Bluetooth adapter. The later Skyline Edge Base and other Berbel models are not confirmed compatible; check the protocol, not just the model name.

## ✨ Features

### 🌬️ Fan and post-run
- **Fan control:** On/off, four selectable speeds and percentage control (25%, 50%, 75%, 100%).
- **Start post-run:** Activate the hood's own after-run timer while the fan is running at an ordinary speed.
- **Post-run status:** Live indication in HA, including activation with the physical remote. The hood handles timing and shutdown.

### 💡 Lights
- **Independent on/off:** Cooktop, effect/normal and optional ceiling/ambience lights.
- **Estimated brightness:** Standard HA sliders with nine modeled levels on supported lights.
- **Relative dimming:** A 1–8-second dimming action (default 1 second).

### ↕️ Lift
- **Lift up, Lift down, Lift stop** buttons on supported hoods.
- No travel timer or inferred position; the hood manages its calibrated endpoints.

### 🔌 Local connectivity
- Direct BLE control via a native BlueZ Bluetooth adapter and Home Assistant's Bluetooth stack.
- Live notification-confirmed status, shared connection, automatic reconnection with backoff, and downloadable diagnostics.
- No control commands on startup or reconnect; idle unload does not change hood state. Unconfirmed commands are not automatically repeated.

## 🏠 Home Assistant entities

A fully equipped hood exposes **9 entities** (from v1.0.0b2):

| Entity type | Count | Controls and status |
| --- | ---: | --- |
| Fan | 1 | On/off, speed |
| Lights | 3 | Cooktop, effect, ceiling |
| Lift buttons | 3 | Up, down, stop |
| Post-run button | 1 | Start post-run |
| Binary sensor | 1 | Post-run active |

Optional controls depend on the hood's configuration. The three former fixed-pulse Dim buttons are removed from v1.0.0b2; existing IDs of the other nine entities are unchanged. Use sliders or the `berbel_2018_ble.dim_light` action instead. Update any dashboard or automation referring to a retired button.

## 📋 Requirements

- Modern Home Assistant Core with Python 3.12+ and shared Bluetooth discovery APIs. No exact minimum HA version is claimed yet.
- A local, native BlueZ Bluetooth adapter within range of the hood. A Bluetooth proxy alone cannot register the required local GATT service.
- A hood using the 2018 HOOD_PER smartphone protocol; one hood per integration.
- HACS is recommended but not required.

## 🚀 Installation

### HACS (recommended)

[![Install Berbel 2018 BLE via HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=wagner-ch&repository=ha-berbel-2018-ble&category=integration)

1. Install and configure [HACS](https://www.hacs.xyz/docs/use/), if necessary.
2. Click the button above, or add `https://github.com/wagner-ch/ha-berbel-2018-ble` to HACS **Custom repositories** as an **Integration**.
3. Download the latest published stable release in HACS and restart Home Assistant.

### Manual installation

1. Download the latest published stable [release](https://github.com/wagner-ch/ha-berbel-2018-ble/releases).
2. Copy the complete `custom_components/berbel_2018_ble` directory to your HA configuration directory, or extract the versioned manual-install ZIP into it. The resulting file must be `/config/custom_components/berbel_2018_ble/manifest.json`.
3. Restart Home Assistant.

No additional Python installation, YAML or host-side service is needed. The domain `berbel_2018_ble` is separate from other Berbel integrations.

## ⚙️ Add to my Home Assistant

[![Add Berbel 2018 BLE to my Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=berbel_2018_ble)

1. Close the original Android app and any previous BLE test scripts.
2. Verify your local adapter is available in HA's Bluetooth settings.
3. Click the button above after installing and restarting, or choose **Settings → Devices & services → Add integration → Berbel 2018 BLE**.
4. Enter your hood's Bluetooth address and leave the adapter as `auto` unless a specific local Linux adapter is required.
5. Allow up to a couple of minutes for the initial notifications. Your supported entities appear once the connection is ready.

## 🔄 Updates

Install new stable releases through HACS or **Settings → Updates**, then restart HA. Keep your existing config entry and entities. Opt into the HACS-managed prerelease switch only when testing beta versions. See the [usage guide](USAGE.md) for rollback, manual-to-HACS migration and beta setup.

## 📱 Usage and limitations

- **Fan:** Press the standard fan controls; level 5, if observed, is displayed but not selectable.
- **Lights:** Use the existing light entities' More info brightness sliders. Brightness is an estimate, not measured; cycling a light off/on resets the estimate to maximum. Remote-only dimming and lost connections can cause drift. An already-on light after reconnect needs off/on before an absolute brightness request.
- **Lift:** The status indicates a selected direction, not actual motion or position. Keep the hood in view, travel area clear and physical remote available. Do not automate lift movements or rely on HA as an emergency stop.
- **Post-run:** The Start post-run button is available when the fan is running on levels 1–4 and the timer is inactive. The sensor reports actual timer activity, not remaining time. One physical test measured approximately ten minutes. Automatic cooktop configuration is not changed.

Bluetooth loss can prevent a dimming or lift stop request. Do not deliberately disconnect while the hood is moving or dimming. See the [detailed usage and hardware regression guide](USAGE.md) for calibration, advanced actions and limitations.

## 🐛 Troubleshooting

- Ensure the hood is powered and within Bluetooth range; close other app/test clients.
- Verify that HA can access the local BlueZ adapter.
- In the integration entry's three-dot menu select **Enable debug logging**, reproduce the problem, then disable logging to download the log. Also download diagnostics.
- For connection phases, experimental diagnostic actions and Connect 2.0 troubleshooting, see the [usage guide](USAGE.md#debugging).

Debug logs and opaque diagnostic payloads can contain device identifiers or other private data; review and redact them before posting. Please report compatibility issues via [GitHub Issues](https://github.com/wagner-ch/ha-berbel-2018-ble/issues) with your hood/remote model, HA version and redacted diagnostics.

## 📚 Documentation and contributing

- [Usage and troubleshooting](USAGE.md) — operation, calibration, advanced actions and hardware checks.
- [Protocol specification and evidence](PROTOCOL.md) — GATT handshake, packet mapping and owner-verified behavior.
- [Roadmap](ROADMAP.md) — completed milestones and [v1.0 release readiness](RELEASE_READINESS.md).
- [Local development](LOCAL_DEVELOPMENT.md) and [release workflow](RELEASES.md) — tests, packaging and beta/stable channels.

Contributions and compatibility reports are welcome. Use a separate branch, add tests where appropriate and open a pull request. Read [AGENTS.md](AGENTS.md) for development and hardware-safety guidelines.

## Related projects

- [dirkbloessl/berbel-ha](https://github.com/dirkbloessl/berbel-ha) — native HA integration developed for Skyline Edge Base; see the [protocol comparison and collaboration assessment](MERGER_ASSESSMENT.md) and the [HOOD_PER discussion](https://github.com/dirkbloessl/berbel-ha/issues/2).
- [tfohlmeister/berbel-remote](https://github.com/tfohlmeister/berbel-remote) — ESP32 BLE remote emulator with MQTT, including a BFB 5/model 751A profile. It uses the physical-remote protocol; check remote compatibility.

Thanks to both projects for their reverse-engineering work.

## 📄 License

[MIT License](LICENSE) — the project's original code, documentation and icon may be used, modified and redistributed with the copyright and license notice retained. See [Third-party notices](THIRD_PARTY_NOTICES.md).

## ⚠️ Disclaimer

This independent community project is unofficial and has no affiliation with, endorsement from or support by berbel Ablufttechnik GmbH. It is provided as-is, without warranty; use it at your own risk. See the MIT license for the applicable terms and limitations of liability. Always follow the manufacturer's instructions and retain the original local/remote safety controls.
