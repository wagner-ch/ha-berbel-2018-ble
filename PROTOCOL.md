# Berbel 2018 smartphone BLE protocol

Reverse-engineering notes, not an official protocol specification. Scope: the owner's 2018-generation Berbel hood advertising as `HOOD_PER`, controlled by the original Android app, and verified using a Linux notebook and native HAOS integration (v0.1.0, v0.2.0 and v0.3.0). The physical remote is reported to be model 751A; that does not make its protocol the same as the smartphone interface.

## Evidence labels

- **Verified**: observed in the live test or owner-confirmed HAOS operation.
- **Source**: derived from decompiled `Hood.java` and `HoodPeripheralDelegate18.java`, or GATT discovery. Mapping exists, but device action/state may not have been physically tested.
- **Hypothesis**: interpretation requiring more evidence. Never expose or execute as proven.

Sources: decompiled Android app excerpts supplied by the owner; GATT attribute enumeration; notebook test `berbel-gatt-test3.log` and reported six-toggle result; v0.1.0 source and the owner's confirmation that it works in HAOS; the owner subsequently reported all v0.2.0 acceptance tests succeeded (ordinary fan levels, off, remote feedback and effect-light regression). No individual raw TX captures were supplied with that confirmation. After merging B03, the owner reported v0.3.0 fully functional and stable on the tested hood. This is overall owner acceptance of the three-light on/off integration, not new per-command captures or evidence of dimming behavior. No source APK, private MAC, pairing credentials or unredacted capture is required in the repository. Do not fetch or redistribute proprietary app source merely to implement this protocol.

## Link and discovery

The smartphone protocol is BLE/GATT, not Classic Bluetooth RFCOMM. Earlier SDP/RFCOMM attempts failed; GATT enumeration and actual BLE control succeeded. Both vendor services are advertised or discoverable on this hood, but it uses the 2018 binary session, selected by the app when manufacturer data begins with version byte `01`. The observed manufacturer company key was `0x02ff`, with three data bytes `01 30 00`. These three bytes identify a device/protocol advertisement, **not** live fan/light state. Do not decode arbitrary manufacturer broadcasts. Initial scan results may vary; target the configured MAC through HA native local discovery.

### 2018 service (working protocol)

| Role | UUID | GATT value handle on tested hood | Properties |
|---|---|---|---|
| Primary service | eb0ebe81-7dd6-489c-b0fc-2ede8e9c37fe | service starts 0x0012 | — |
| RX (client→hood) | 00a12d11-2172-4aae-869e-777e169ea742 | 0x0014 | Write / Write without response |
| TX (hood→client) | 69d54653-9e77-440a-8bf7-008f31665cd7 | 0x0016 | Read / Notify |
| CF (hood→client) | 5028feb8-ff3a-4c41-97f2-44d76d01edd9 | 0x0019 | Read / Notify |
| Unknown | 6480cc02-50f9-4c89-95a0-793a810e4ef0 | 0x001c | Read / Write / Notify |
| Unknown | ede84c25-0440-46e1-b564-56fc2fe4af2e | 0x001f | Read / Write / Notify |

CCCD standard UUID `00002902-0000-1000-8000-00805f9b34fb`. TX CCCD observed at 0x0017 and CF at 0x001a. Use UUIDs and Bleak `start_notify`, never fixed handles; handles are for diagnosis only. No confirmed meaning for the two extra characteristics; do not write to them or presume they carry brightness.

### Legacy service (out of scope)

- Service `52017769-797c-4cdd-9ff7-628b4eae5c9f`
- RX `58f49d41-c83e-4e5d-afe6-f3257c56effa`
- TX `204c70ff-3227-4c46-a862-59d9f201b272`
- CF `51a6bb05-25ce-40a4-b184-c91afbb4327e`

Older app logic sends ASCII command strings with prefix `1234` (URL encoded), whereas the 2018 delegate sends one byte without this prefix. Presence of both services on a hood is not evidence that both control paths work. No legacy support is implemented. Do not mix protocols.

## Session handshake — critical, verified

A local primary service with UUID `eb0ebe81-7dd6-489c-b0fc-2ede8e9c37fe` must be registered with BlueZ's `org.bluez.GattManager1.RegisterApplication` on the **same adapter** used by the outgoing BLE client. On the tested hood, an empty primary service suffices; no extra characteristic, advertisement or MAC spoofing is needed.

1. Select the local HA-discovered BLEDevice and derive its BlueZ adapter path from native device details; reject proxies.
2. Open a system D-Bus connection, export an ObjectManager and local GattService1 with UUID above and Primary=true, then register. Keep the owner connection open.
3. Allow the registration to settle (the working baseline waits 2 seconds).
4. Connect using Bleak (current timeout 60 seconds). Subscribe TX first, then CF.
5. Wait for both initial notifications (current timeout 25 seconds). Only now is the session initialized and commands permitted.
6. Send a single byte to RX using `write_gatt_char(RX_UUID, bytes([...]), response=False)`. Confirm with a matching TX notification in the current session; no blind retries. The verified effect command is 08.
7. Disconnect BLE before unregistering the local GATT application and closing D-Bus.

Ordinary GATT writes before registering this local service returned successful ATT writes but did not change the hood or emit notifications. The app's reverse GATT service discovery is the likely reason, not the physical remote's vendor MAC restriction. The working local service registration is proven; universality across models is not.

No `ConNach-` command was needed in the successful notebook and HAOS tests. The Android delegate issues it from its CF callback up to twice; it is a configuration-related command, not a proven read-only handshake. Do not copy that workaround.

## TX state payload

The Android app consumes the first three bytes, forming an unsigned 24-bit little-endian value. Example live notifications had **four bytes**; preserve the entire payload in diagnostics. Reject fewer than three bytes; do not attach a meaning to extra bytes.

`value = int.from_bytes(payload[:3], "little")`. Bit zero is the LSB of byte zero. Fields below are Source except the confirmed effect bit, ordinary fan levels (owner's v0.2.0 acceptance), and the cooktop/ceiling on/off integration accepted in v0.3.0. No new individual raw frames were provided for v0.3.0.

| Bit(s) | Field | Meaning |
|---|---|---|
| 0–2 | Fan level | 0 off, 1–5 levels; 6–7 unknown/reserved |
| 3 | Cooktop light | Active cooktop illumination |
| 4 | Coal filter | Saturation indication |
| 5 | Trailing | After-run active |
| 6 | Circulation | Recirculation active |
| 7–8 | Lift direction selection | 0 none, 1 (01) up selected, 2 (10) down selected, 3 reserved/unknown; not motor feedback |
| 9 | Effect light | Active, verified against actual light |
| 10 | RGB | RGB/fading active |
| 11 | Fat filter | Saturation indication |
| 12–18 | Unknown | Do not infer fields |
| 19 | Ceiling light | Active ceiling/ambience illumination |
| 20 | Autorun reset | Adjustment/learning active |
| 21–23 | Unknown | Do not infer fields |

Fixtures from the notebook:

| Raw TX | Fan (decoded) | Cooktop (decoded) | Effect (observed) | Ceiling (decoded) |
|---|---:|---|---|---|
| `0b 80 08 00` | 3 | on | off | on |
| `0b 82 08 00` | 3 | on | on | on |

Only the effect transition was physically verified in this experiment. Other fields are decoded from source-derived mappings, not direct observations. Six successive 08 writes alternated the light on/off with corresponding changes between these TX frames. HAOS v0.1.0 effect operation also confirmed by owner.

TX reports on/off, fan level, flags and lift direction selection, **not** brightness values, physical lift movement or lift position. A quiet device need not send periodic notifications; lack of up-to-date advertisements during an active BLE session does not itself prove a disconnect.

## CF capability/configuration payload

Same first-three-byte little-endian framing. Do not treat these values as live states.

| Bit(s) | Capability |
|---|---|
| 0 | Effect light |
| 1 | Recirculation |
| 2 | Ceiling light |
| 3 | Lift |
| 4 | Cooktop dimmer |
| 5 | Effect dimmer |
| 6 | Automatic after-run configuration (not a manual post-run presence flag) |
| 7 | Automatic mode |
| 8–10 | Fan characteristic curve: encoded 0–4 maps to curve 1–5; otherwise unknown |
| 11 | RGB/fading |
| 12–23 | Not decoded by this app |

Observed CF `bf 01 00` decodes to capabilities: effect light, recirculation, ceiling light, lift, cooktop dimmer, effect dimmer and automatic mode; no automatic after-run bit; curve 2; no RGB bit. CF may vary by model/configuration. It does not expose a distinct ceiling-dimmer capability in the supplied callback, even though the app maps ceiling dim commands. Never infer number of fan levels from curve.

## RX command catalogue (2018)

All values are hexadecimal one-byte payloads, **not** ASCII strings. 08 was physically confirmed during v0.1.0; the owner accepted v0.2.0 fan control (00–04) and reported v0.3.0 fully functional (including the independent cooktop and ceiling light entities). The owner also accepted all three dimming start/stop pairs in the v0.4.0b3 supervised test; other mapped bytes remain candidates until tested with the initialized session. Many config commands are intentionally out of scope.

### Normal operation

| Hex | Decimal | App command / inferred function | Evidence |
|---|---:|---|---|
| 00 | 0 | Fan off (app resource `Luft-Aus`; default byte for unmatched app input) | Verified by owner acceptance on tested hood |
| 01 | 1 | `-Luft-1-` (fan level 1) | Verified by owner acceptance on tested hood |
| 02 | 2 | `-Luft-2-` (fan level 2) | Verified by owner acceptance on tested hood |
| 03 | 3 | `-Luft-3-` (fan level 3) | Verified by owner acceptance on tested hood |
| 04 | 4 | `-Luft-4-` (fan level 4) | Verified by owner acceptance on tested hood |
| 05 | 5 | `-Luft-4F` (alternate level 4 / level 5, possibly intensive) | Source; availability/meaning unverified |
| 06 | 6 | `Nachlauf` (manual post-run activation) | Owner verified in v0.6.0b1 |
| 07 | 7 | `AutResSt` (automatic/learning action) | Source, exact semantics unverified |
| 08 | 8 | `-Effekt-` (effect/normal light toggle) | **Verified** |
| 09 | 9 | `Kochfeld` (cooktop light toggle) | Owner acceptance of v0.3.0 |
| 0a | 10 | `HaubeAuf` (lift up / clear up selection) | Owner verified v0.5.0b2 |
| 0b | 11 | `Haube-Ab` (lift down / clear down selection) | Owner verified v0.5.0b2 |
| 0c | 12 | `-R-G-B--` (RGB/fading) | Source |
| 0d | 13 | `Deckenbeleuchtung` (ceiling/ambience toggle) | Owner acceptance of v0.3.0 |
| 0e | 14 | `-Umluft-` OR `-Abluft-` (same action, likely mode toggle) | Source |
| 0f | 15 | `DimStart` (cooktop dim start) | Owner accepted paired 0f/10 test on this hood |
| 10 | 16 | `DimStop-` (cooktop dim stop) | Owner confirmed stable brightness after paired pulse |
| 11 | 17 | `DimEffektStart` (effect dim start) | Owner accepted paired 11/12 test on this hood |
| 12 | 18 | `DimEffektStop-` (effect dim stop) | Owner confirmed stable brightness after paired pulse |
| 25 | 37 | `DimDeckenbeleuchtungStart` (ceiling dim start) | Owner accepted paired 25/26 test on this hood |
| 26 | 38 | `DimDeckenbeleuchtungStop-` (ceiling dim stop) | Owner confirmed stable brightness after paired pulse |

### Configuration and maintenance — do not send during normal operation

| Hex | App command | Notes |
|---|---|---|
| 13–17 | `ConLuK1-`, `ConLuK2-`, `ConLuK3-`, `ConLuK4-`, `ConLukd-` | Fan curve config |
| 18 | `ConMulti` | Meaning unclear |
| 19 | `ConEffek` | Effect-light config |
| 1a | `ConDimm-` | Cooktop dim config |
| 1b | `ConDimmEffekt-` | Effect dim config |
| 1c | `ConLift-` | Lift config |
| 1e | `ConNach-` | After-run config; app workaround |
| 1f, 20 | `ResFact1`, `ResFact2` | Possible factory reset; never test casually |
| 21 | `ResFett-` | Fat-filter reset |
| 22 | `AutoMat-` | Automatic config |
| 23 | `ResKohle` | Coal-filter reset |
| 27 | `ConR-G-B` | RGB config |

No mapping for 1d or 24 in the provided delegate. Unrecognised app strings fall through to 00 — do not copy this behavior into a new integration. Never convert an unknown command into fan off.

## B04 — Dimming evidence and relative beta control

The Android 2018 delegate maps the following actions. The callback parses only the first three TX/CF bytes and does not decode a brightness field. Existing notebook TX notifications sometimes contain a fourth byte; its meaning is not known. Each extra characteristic was reported readable/notifiable (and writable), but its purpose and payload format are unknown. Neither the app's command names nor the GATT properties establish how a ramp behaves on the hood.

| Light | Start byte | Stop byte | Known capability |
|---|---|---|---|
| Cooktop | `0f` | `10` | CF bit 4 (cooktop dimmer) |
| Effect/normal | `11` | `12` | CF bit 5 (effect dimmer); CF bit 0 for light presence |
| Ceiling/ambience | `25` | `26` | CF bit 2 only establishes ceiling presence; no distinct ceiling dimmer capability decoded |

No absolute set-brightness command, direction bit, ramp-complete acknowledgement, bounded run time, step size or disconnect-stop guarantee has been demonstrated. A TX on/off bit that stays on while dimming cannot confirm a brightness change. Do not equate GATT success with a physical stop, and do not estimate a percentage from time alone. The initial diagnostic betas kept on/off-only entities. See the later b5 estimate model; it does not add actual brightness feedback.

### Owner's remote observations (v0.3.0)

The owner reported on 2027-01-01 that releasing the dimmer button stops the brightness ramp immediately, the next hold reverses the direction, and brightness is not retained when switching off/on (it appears to return to full brightness). Holding the button continuously automatically reverses the ramp at both the minimum and maximum brightness; the ramp does not remain at either endpoint while the button is held. The owner clarified that the log below initially covers cooktop dimming and later effect/normal light dimming. These are observations through the physical remote, not yet verification of the smartphone-protocol start/stop bytes or behavior when a BLE connection is lost. No per-light endpoint or timing measurements were provided; ceiling dimming remains untested in this excerpt.

The supplied HA debug excerpt contains 14 TX notifications and no CF notifications. There are only three distinct four-byte frames:

| Raw TX | Count | Fan | Cooktop | Effect | Ceiling |
|---|---:|---|---|---|---|
| `00 82 00 00` | 2 | off | off | on | off |
| `08 82 00 00` | 11 | off | on | on | off |
| `08 80 00 00` | 1 | off | on | off | off |

The fourth byte was always zero. The only changing bits are the already-known light on/off flags; repeated identical frames provide no observable brightness, ramp direction or progress. Although the tested lights are now identified as cooktop and effect, no precise per-light event timestamps were provided, and the log does not show the ceiling light on. The automatic reversal at both endpoints also means a long hold cannot be assumed to set minimum or maximum brightness. The capture cannot establish whether a separate feedback channel exists, whether all three dimmers behave identically, or whether the apparent full-brightness reset is exact.

### Owner's v0.4.0b2 diagnostic results (2027-01-01)

Three independent 60-second captures during normal physical-remote dimming each completed without errors or dropped events. The aggregate below includes initial TX/CF snapshots, reads and notifications. Values are opaque; the capture does not establish that the unknown characteristics have no other purpose.

| Tested light | TX observations (count) | CF (count) | Unknown 6480cc02… (count) | Unknown ede84c25… (count) | Total |
|---|---|---|---|---|---:|
| Cooktop | `08 80 00 00` (11) | `bf 01 00` (3) | `00` (28) | `00` (26) | 68 |
| Effect | `08 80 00 00` (3), `08 82 00 00` (9) | `bf 01 00` (3) | `00` (26) | `00` (26) | 67 |
| Ceiling | `08 82 08 00` (9) | `bf 01 00` (3) | `00` (26) | `00` (26) | 64 |

In all 199 events, changes were limited to already-known light state bits; no brightness-related changes appeared. Both unknown characteristics always returned one byte `00` during these captures. Neither a brightness field nor an absolute setter is established. This is negative evidence on the tested hood, not a proof about all models or unobserved values.

The owner also timed the physical remote from maximum to minimum for all three lights: approximately 8–9 seconds, followed by automatic reversal at minimum. Timing is approximate (stopwatch and hood response latency). A roughly 17-second round trip is only an estimate assuming the other ramp direction has similar timing. It is not a calibrated brightness scale or a predictable absolute setter.

### Owner-approved v0.4.0b3 supervised BLE test

The owner separately approved verifying the six source-derived start/stop bytes with short 0.5, 1 or 2 second host-timed pulses. At the time of this test proposal, this was **not yet** hardware acceptance of BLE dimming or a normal automation API. The admin-only test requires that the chosen light is on and its known CF capability is present (ceiling presence only, plus the owner's physical observation). No writes to the extra characteristics. The existing lock and initialized same-session client are required; do not queue tests or retry. Start is attempted once; paired stop is attempted once at the deadline, on interruption, or on uncertain start delivery while the original client remains physically connected. The deadline includes start-write time; stop submission has its own bounded timeout. No stop is sent on a new session. Failed or unavailable stop cannot be assumed safe; an uncertain result blocks further test pulses until the owner checks the lamp and reloads the integration. No deliberate disconnect-mid-ramp tests.

An ATT write submission or repeated TX frame **does not** prove the lamp dimmed or stopped. The result remains unconfirmed and the owner must observe direction, brightness change and physical stop for each light. Use the remote to recover if unexpected dimming continues. The b3 test action itself did not expose percentages or a brightness slider. See ROADMAP.md B04-A3 and USAGE.md for the supervised procedure.

### Owner's v0.4.0b3 acceptance and v0.4.0b4 relative candidate

On the tested hood, the owner reported that cooktop dimming operated via the BLE action: a 0.5-second pulse was nearly imperceptible, 1 second was noticeable, another pulse reversed direction, and brightness remained stable after the action ended. The owner further confirmed the effect and ceiling tests worked and brightness remained stable after stop. Downloaded diagnostics for cooktop and ceiling 1-second pulses record both correct start/stop submissions, respectively `0f/10` and `25/26`, with no connection error; effect acceptance is the owner's physical report, not a separate raw trace. All three pairs are thus owner-confirmed for normal operation on this hood, not universally validated and not evidence of firmware behavior when the connection drops.

The owner approved a v0.4.0b4 beta with one **Dim** button per supported light (fixed 1 second) and an explicit relative action accepting whole-second durations 1–8 (default 1). The old short supervised test action remains available. No direction or level setting is implied. At preparation time longer pulses had not yet been individually hardware-tested; the host deadline includes start-write time, caps stalled start writes at 2 seconds and allows one bounded stop attempt. Turning the same light off interrupts its pulse and then uses the existing confirmed toggle path; other ordinary requests serialize. A pulse cannot be queued across sessions, repeated automatically or reported as physical stop confirmed by software. Disconnect during dimming still cannot guarantee stop; remain near the hood with the remote and do not automate the beta. No deliberate disconnect testing.


### Owner acceptance of b4 and reset evidence for b5

On 2027-01-01 the owner reported that b4 works perfectly in normal use and accepted the remaining disconnection limitation for this beta. An 8-second hold is almost perfect for traversing maximum to minimum. The owner additionally confirmed that off/on always restores maximum brightness and that the first following dimming direction is down. Holding the remote dimmer when the light is off turns it on and does not begin dimming even if held. These are owner observations on this hood, not a separate trace for every duration/model or a measured brightness scale.

The owner requested a timer-based brightness and direction helper for each light. b5 implements a **modeled** continuous position in [1, 9], rounded to a nine-level slider, with a default 8-second full sweep (per-light calibration 6–8 seconds). A confirmed off-to-on TX edge anchors the estimate at 9/down. Initial TX already on does not establish an anchor. An uninterrupted successful start/stop pair advances the model by requested hold time, with reflection at endpoints and reversal on the next pulse. For example from 7/up to 2, the modeled pulses are 0.5s, a 0.3s gap, then 5.5s, not 5s. Near an endpoint the model may use the automatic reversal within a single bounded pulse. Assumptions of constant ramp rate and reversal relative to the final travel direction after crossing an endpoint remain unverified; actual brightness cannot be confirmed.

State updates are explicitly estimates, independent from authoritative TX on/off bits. No timer is started by initialization, remote notifications or reconnect; a user brightness request on an off light first obtains confirmed on, then dims if needed. Unknown starting position requires explicit off/on; do not silently cycle an on light. Remote-only dimming while already on is undetectable. A session loss or interrupted pulse invalidates estimates; failed stop still requires owner inspection and reload. All pulses use the same b4 bounded start/stop implementation, one lock and original session. Never claim these estimates are physical brightness readings.

### Owner acceptance of b5 and v0.4.0 promotion

The owner installed v0.4.0b5 in Home Assistant, found the slider in the existing light entity's More info view, and reported that it works perfectly. The owner requested promotion to stable v0.4.0. This records overall normal-operation hardware acceptance on the owner's hood; individual slider sequences, exact brightness measurements, reversal/latency at endpoints and disconnected stop were not independently logged or proven. The 99 offline automated tests passed for the accepted b5 code. The stable release must retain the same runtime implementation and limitations: estimated brightness/direction, no observable dimming feedback from the physical remote while the light is on, explicit off/on resynchronization, bounded pulses and uncertain-stop recovery. No new protocol claims or lift commands follow from this acceptance.

### B07 presentation change (v1.0.0b2)

The owner asked to retire the three fixed 1-second Dim button entities in favor of the existing brightness sliders and duration-based action. No change to the RX start/stop pairs, duration bounds, direction model, command serialization, confirmation or hardware limitations. The historical b4 button acceptance above remains part of the evidence record; it is not a claim that those buttons are still exposed in v1.0.

## B05 — Lift evidence and supervised beta

The Android 2018 delegate maps `HaubeAuf` to RX `0a` and `Haube-Ab` to RX `0b`. CF bit 3 indicates lift capability. The TX field at offsets 7–8 represents a direction selection (latch), not confirmed motor movement. Values 0/1/2 mean none/up/down; 3 is reserved/unknown. The original source-derived boolean names `lift_up` and `lift_down` indicate these selected directions only.

Owner observations with the physical remote:
- Each direction drives toward its calibrated travel limit. Upward travel slows near the top (approximately the last 10 cm).
- Pressing the same direction during travel stops it; pressing the opposite direction during travel reverses it, in either direction.
- At the lower endpoint, the motor stops without a TX change, and the remote's down indicator remains active. Pressing down again clears the selection; pressing down again selects it without further movement at the limit.

Representative frames from the owner’s passive v0.5.0b1 log:

| Raw TX | Lift selection |
| --- | --- |
| `00 80 08 00` | None |
| `00 81 08 00` | Down |
| `80 80 08 00` | Up |

The first down selection persisted for approximately 46 seconds until manually cleared; this is **not** a travel-time measurement. There was no separate lower-arrival notification. Further down and up presses alternated between selected and none, in agreement with the remote observations. The upper endpoint latch behavior and exact TX sequence on physical reversal were not separately captured. No endpoint bit, absolute position, actual motor feedback, or safe behavior on lost link has been established.

### B05-B — v0.5.0b2 supervised BLE validation

The admin-only `test_lift_command` action requires `supervised: true`, a ready session and CF lift support. It proposes up/down selection via the source-derived bytes; requesting an already-selected direction is a no-op. Stop clears the selected direction by sending that direction's byte once, expecting a fresh TX with selection 0. No selected direction or reserved value 3 cannot authorize a stop write. A matching TX establishes the latch only, **not** mechanical movement or stop. Busy actions are rejected, not queued; the operator must use the physical remote if HA cannot stop the lift. The existing command lock and session guard remain in force. Uncertain delivery blocks subsequent lift tests until the owner checks the hood and reloads the integration. No automatic movement, stop, retry or endpoint inference.

The owner tested v0.5.0b2 using the supervised HA action and reported successful commands in both directions, physical stop via the stop action, reversal, and continued motion (no change) when requesting the already-selected direction. In both directions the hood slowed approximately 5–10 cm before its calibrated endpoint and stopped autonomously. This establishes normal-operation BLE direction and direction-dependent stop on the tested hood, including normal endpoint behavior. The owner did not supply new TX traces or verify stop during lost connection; physical motion/position and endpoint indication remain unknown.

### B05-C — v0.5.0b3 native buttons

Add three HA buttons (Lift up, Lift down, Lift stop) after initialized CF advertises the lift. The buttons use the same validated selection/confirmation path as the b2 test action, with no autonomous movement or change in wire commands. Up/down remain available for a known selection, including the already-selected direction (no write); stop is available only when up or down is selected. Clearing an endpoint's retained selection is not evidence that the motor was moving. All buttons become unavailable on loss of readiness/capability, reserved selection or uncertain delivery until recovery. The existing diagnostics retain the selected direction and explicitly unknown physical motion. Do not expose a position, moving/stopped binary sensor or cover state. Busy actions are rejected and a lost link can prevent stop; keep the physical remote available. The owner installed and tested v0.5.0b3 and reported that the lift buttons work perfectly, requesting stable v0.5.0. This establishes normal-operation entity acceptance on the tested hood, not a separately logged verification of each regression step. No additional TX traces, endpoint feedback or lost-link tests were supplied. Stable v0.5.0 promotes the same implementation and limitations.

## B06 — Manual post-run evidence and v0.6.0b1

The supplied decompiled app archive includes its merged string resources. Manual post-run uses the source-derived one-byte command RX `06`; its UI only requests activation when the fan is running. The app resources for fan off, after-run cancellation and automatic after-run are distinct strings, but the latter two have no dedicated mapping in the 2018 delegate and would fall through to the default 00 byte. Their real effects are not independently validated; do not use that fallback to implement cancel or emulate the automatic mode.

Owner's passive physical test on stable v0.5.0 (selected anonymized frames):

| Event | TX | Fan level | Post-run active |
| --- | --- | --- | --- |
| Fan level 1 | `09 82 08 00` | 1 | No |
| Manual post-run pressed | `29 82 08 00` | 1 | Yes |
| Approximately 10 min 1 s later | `08 82 08 00` | 0 | No |
| Cooktop automation starts fan and light | `0b 80 00 00` | 3 | No |

The XOR change on activation is 20 in the first byte (bit 5). The actual fan remained at level 1 during manual post-run and stopped automatically on timeout; this verified TX feedback before BLE activation was tested. The duration is a single observed interval, not a configurable or guaranteed timer. No remaining-time field is known.

The owner also reported Connect 2.0 normally activates the cooktop light and fan level 3 on cooking, then level 1 plus automatic post-run when cooking stops. In this capture the start occurred, but the expected off transition did not occur. No current CF snapshot or cause is established. Earlier observed CF `bf 01 00` indicates automatic mode enabled (bit 7) and automatic post-run configuration clear (bit 6). These are separate configuration fields, not manual post-run support. The app has separate named configuration mappings `1e` and `22`, and the decompiled callback attempts `1e` twice on initial CF receipt, apparently as a workaround. Do not copy that behavior, infer Connect 2.0 ownership from those bits, or change configuration to investigate. Earlier manual experimentation included `1e` without confirmed application. The stable native integration does not send `1e`, `22` or learning/configuration commands.

The v0.6.0 implementation exposes a Start post-run button and a read-only Post-run active binary sensor. No distinct manual post-run presence flag exists in the source; availability requires a ready session, known ordinary running fan level (1–4), and inactive trailing flag. The command rechecks latest TX under the shared lock, writes `06` once with no response, and requires a fresh TX with bit 5 set. A repeated request when active is a no-op; no command is sent when off, unavailable or outside ordinary levels. No optimistic status, artificial countdown, fan-speed override, configuration/cancel/learning commands or automatic retry. The sensor reports bit 5 independently of fan level and how post-run was initiated. A failed command follows the existing invalidate/reconnect path. The owner tested v0.6.0b1 and confirmed normal BLE post-run activation, including the physical remote's illuminated post-run indicator after HA activation. Activating from the physical remote also updated the HA post-run sensor. No new raw TX captures, individual timer durations or Connect 2.0 off-transition results were supplied. This establishes normal-operation acceptance on the tested hood, not a proof of other models' behavior. Stable v0.6.0 retains the same runtime implementation.

## Open questions / verification work

- Fan levels and off: owner accepted 00–04 in v0.2.0. After-run configurations beyond the tested hood and command 05 remain unverified. Do not assume 05 is a normal selectable speed or that a successful write alone stops the fan.
- Full light actions: v0.3.0 exposes 09 and 0d using the independently decoded TX bits and shared confirmation lock. Owner reported v0.3.0 fully functional and stable; retain the individual hardware checklist for regression tests. No separate TX captures were supplied. CF bit 2 gates ceiling presence, CF bit 0 gates effect support; cooktop has no explicit presence flag. Confirm hardware names with owner.
- Dimming: no confirmed brightness feedback or absolute brightness setter. Start/stop mapping is not enough to derive a reproducible percentage; remote direction/cycle and approximate timing are known; normal BLE start/stop and stable brightness after short pulses were owner-confirmed for all three lights. b4 normal operation and an approximately eight-second traversal were owner-accepted. The owner accepted the b5 estimated brightness slider in normal use; actual delivery timing, precise endpoint/direction behavior, failure and disconnect behavior remain uncertain. Never present estimates as measured brightness.
- Lift: ordinary direction, both same-direction stops and reversals, calibrated travel limits and the persistent lower-endpoint selection have been owner-observed; see B05. Normal BLE direction/stop, reversal, same-direction no-op and autonomous endpoint slowdown/stop were owner-confirmed in v0.5.0b2; native lift button operation was accepted in v0.5.0b3. Physical movement feedback, absolute position, endpoint state and safe behavior on disconnect remain unverified. Investigate via supervised evidence, not blind command probing.
- Remote/app coexistence, service registration across repeated reboots, variations across models: check manually. Do not promise broad compatibility based on one hood.
- No raw command service for routine users. If a standalone diagnostic test is needed, request the owner's approval for specific bytes and explain physical effects first.

## Release evidence policy

For every promoted command, record software version, observed TX before/after, actual physical behavior, and whether a physical remote action updated HA. Mark source-derived capabilities separately. Do not include private addresses, personal logs or credentials.
