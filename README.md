# Berbel 2018 BLE — Home Assistant custom integration 0.1.0

Diagnostic first release for the 2018 smartphone protocol (HOOD_PER). It is designed for Home Assistant OS with a local Bluetooth USB adapter passed through to the HA virtual machine, and uses HA's own Bluetooth discovery plus BlueZ D-Bus and Bleak. It does not use MQTT, an ESP32, a Raspberry Pi bridge or MAC spoofing.

## Install

1. Close the Berbel Android app and stop any previous test script that connects to the hood.
2. Check **Settings → Connectivity → Bluetooth → Adapters** in HA (or **Devices & services → Bluetooth** on older versions). The local USB Bluetooth adapter should be installed and operating. No proxy is required.
3. Extract the ZIP. Copy the complete `berbel` directory to `/config/custom_components/`, so that `/config/custom_components/berbel-2018-ble/manifest.json` exists. The README and tests are not needed in HA.
4. Restart Home Assistant Core (Settings → System → Restart Home Assistant).
5. Open **Settings → Devices & services → Add integration**, search **Berbel 2018 BLE**, and enter the hood's Bluetooth address (default: `90:FD:9F:49:D0:30`). Leave adapter as `auto` unless you need to restrict it to a specific local Linux adapter, such as `hci0`.
6. The entry and its light entity appear immediately. Allow up to a couple of minutes for discovery, connection and initial notifications. The light remains unavailable until both TX and CF are received.
7. Toggle the **Effect light** entity on and off, waiting for each action to finish. Check that the actual light changes. If possible, also use the physical remote and check whether HA tracks its state.

No extra YAML, Python installation or host-side service is needed. The integration uses the Bleak and dbus-fast Python libraries installed with HA's Bluetooth stack, avoiding separate dependency version pins. A local adapter is mandatory: BlueZ cannot expose this local GATT service through an ESPHome Bluetooth proxy.

## Scope of this initial release

- One hood, one local adapter, one light entity: effect/normal light, on/off only.
- Live TX/CF decoding and downloadable integration diagnostics (including fan level and the cooktop/effect/ceiling state bits).
- Connection retries with backoff, notification-confirmed state and unload cleanup.
- No state change on startup. If turning the light on/off is unnecessary, no command is sent. If a command fails or is unconfirmed, it is **not repeated**; the integration reconnects and reads actual state via fresh notifications.

Fan, other light controls, dimming and lift entities are intentionally not exposed yet. The goal is to verify that HAOS can reproduce the local GATT service handshake and the effect-light control already proven on a Linux notebook. The lift should not be tested unattended. Dimming commands in the decompiled app are start/stop rather than absolute levels; brightness feedback is not established.

## Debugging

Use the integration entry's three-dot menu → **Enable debug logging**, then reproduce the problem. Disable debug logging to download the logs. The three-dot menu also offers **Download diagnostics**.

Or add to `configuration.yaml` (merge into any existing logger section):

```yaml
logger:
  default: info
  logs:
    custom_components.berbel: debug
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
- **waiting_for_notifications**: local service registered and BLE connected, but the hood did not send the initial state/config. This is the key initialization failure; no light command will be sent.
- **effect command unconfirmed**: the command was attempted, but no matching TX state was received. The integration will reconnect without automatically toggling again.
- **ready**: both TX and CF received. Test actual control.

If setup fails, send the downloaded diagnostics and debug log. Remove the integration or disable it before using another BLE client. Reloading or removing it disconnects the BLE link and unregisters its local GATT service; it does not switch the hood or its lights off.

## Protocol notes

- Local primary GATT service: `eb0ebe81-7dd6-489c-b0fc-2ede8e9c37fe`. An empty primary service sufficed in the notebook test. It is registered via `org.bluez.GattManager1` on the same adapter selected for the outgoing connection, before connecting. No local advertising.
- Remote 2018 service: same UUID.
- RX (write without response): `00a12d11-2172-4aae-869e-777e169ea742`.
- TX (notify): `69d54653-9e77-440a-8bf7-008f31665cd7`.
- CF (notify): `5028feb8-ff3a-4c41-97f2-44d76d01edd9`.
- Effect command: one byte `08`. TX bit 9 (byte 1, bit 1) is the state.
- TX first three bytes are little-endian. Extra bytes are preserved in diagnostics. No commands are sent to config characteristics, including the app's ConNach- workaround.

## Validation

This code targets modern HA Core (Python 3.12+ with config entry runtime_data and shared Bluetooth discovery APIs). The pure protocol, fake-client lifecycle and command behavior can be tested using `python3 -m unittest discover -s tests -v` from the extracted archive root. The physical HAOS BlueZ registration permissions and hardware behavior still need to be tested on your VM. The code has not been run on a live Home Assistant instance or with a real Bluetooth adapter in the development environment.

HA Bluetooth developer reference: https://contributors.home-assistant.io/core/integrations/bluetooth/
