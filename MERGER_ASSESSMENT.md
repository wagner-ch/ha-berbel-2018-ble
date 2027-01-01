# Possible collaboration with berbel-ha (newer hoods)

**Assessment only; no code from the other project is incorporated.** The current stable domain remains `berbel_2018_ble`. The user requested a feasibility review alongside B07, not a merger before v1.0.

Compared the v0.6.0 2018 integration with [dirkbloessl/berbel-ha at commit 80bf534](https://github.com/dirkbloessl/berbel-ha/tree/80bf534f9b28a13aee1a1193a5f580b48f9471bd). The other project describes support for Skyline Edge Base specifically, not every newer hood. Its current manifest reports version 0.1.0. No second hood was available for independent testing. The owner identifies the tested 2018 HOOD_PER hood as the original white Skyline Edge ceiling-lift model with large front and rear LED effect-light panels; the later Skyline Edge Base has a different lighting design according to the owner. Similar model names are not evidence of shared BLE protocol.

## Both use BLE, but the application protocols differ

| | 2018 HOOD_PER (this integration) | Skyline Edge Base (other integration) |
| --- | --- | --- |
| Discovery | Manual BLE address; native BlueZ path required | Advertised SKE/BERBEL name match and HA discovery |
| Service/characteristics | 2018 service `eb0ebe81-7dd6-489c-b0fc-2ede8e9c37fe`; separate RX, TX, CF UUIDs | F006 characteristic family: F006F005 status, F006F006 command/brightness, F006F007 color temperature |
| Initialization | Local GATT service registration on same adapter **before** connect, subscribe TX then CF, require both | Ordinary BLE client via bleak-retry-connector and read operations; no local GATT server in inspected code |
| Commands | Single-byte commands; fan levels absolute; lights/lift directional toggles | 31-byte absolute fan/light command frames; separate color data writes |
| Feedback | Push TX notifications, CF capabilities, same-session command confirmation | Coordinator polls state, brightness, color every 18 seconds and can refresh after commands; timed connection pooling |
| Fan | Four selectable levels, fifth monitor-only | Three selectable levels |
| Lights | Cooktop, effect, optional ceiling; nine estimated brightness levels | Top and bottom, explicit brightness data and color temperature |
| Post-run | Native start button and TX status sensor | Status sensor; no activation command implemented |
| Lift | Native up/down/stop buttons, direction latch only | No lift control implemented in inspected code |
| Proxy | Not supported because local GATT service is required | Uses HA discovery and standard BLE client; proxy operation is plausible, not demonstrated by our review |
| HA domain | berbel_2018_ble | berbel |

Evidence: upstream [BLE constants](https://github.com/dirkbloessl/berbel-ha/blob/80bf534f9b28a13aee1a1193a5f580b48f9471bd/custom_components/berbel/berbel_ble/const.py), [client](https://github.com/dirkbloessl/berbel-ha/blob/80bf534f9b28a13aee1a1193a5f580b48f9471bd/custom_components/berbel/berbel_ble/client.py), [coordinator](https://github.com/dirkbloessl/berbel-ha/blob/80bf534f9b28a13aee1a1193a5f580b48f9471bd/custom_components/berbel/coordinator.py), [config flow](https://github.com/dirkbloessl/berbel-ha/blob/80bf534f9b28a13aee1a1193a5f580b48f9471bd/custom_components/berbel/config_flow.py), and local [protocol evidence](PROTOCOL.md). These are different smartphone-side protocols; the F004 physical-remote protocol from the separate ESP32 project is yet another path, not a drop-in replacement for either app protocol.

## Proposed architecture if both maintainers agree

A unified integration is technically possible. Prefer **separate backends behind a small common interface**, not one shared GATT implementation:

```text
Home Assistant discovery / config flow / entity platforms
                |
       versioned capabilities & state interface
                |
       +--------+--------+
       |                 |
   HOOD_PER backend   F006 backend
   local GATT setup   read/command/refresh
   TX / CF pushes     connection pooling
```

- Select the backend before permitting any control, using validated GATT UUIDs plus discovery metadata and user confirmation when unclear. Names/advertisements alone are clues, not sufficient to authorize a write. For HOOD_PER use native adapter and registration path; never probe by issuing control commands. Unknown models fail closed. Keep backend-specific initialization/confirmation, no generic automatic retries for toggles.
- Common state should allow unknown/not-supported independently per field. Represent light channels and brightness semantics explicitly (estimated versus reported), selectable fan speed count, color support, lift and post-run capability. Do not map the two newer light zones to the three old zones without evidence.
- Keep shared HA device/entity presentation only where semantics actually agree. Preserve the 2018 single-session/lock invariants, established safe stop behavior, and owner-verified command mapping. Add separate backend fixtures and cross-protocol rejection tests.
- Both repositories carry MIT licenses (upstream [LICENSE](https://github.com/dirkbloessl/berbel-ha/blob/80bf534f9b28a13aee1a1193a5f580b48f9471bd/LICENSE)). Source reuse is possible subject to retaining applicable copyright and permission notices and verifying the provenance of any additions. Attribution to both maintainers belongs in a consolidated release. No claim is made about third-party firmware or app rights.

## Project and migration options

1. **Start with collaboration, not consolidation.** Share protocol notes, compare tests/HA entities and agree intended models. Keep separate HACS repos and working installations. This is the least risky immediate option.
2. **Shared library/backend API**, used by separate HA integrations. Domain and entity IDs can remain unchanged; both maintainers can gradually align contracts. This can later feed a unified integration, but introduces a versioned dependency and coordination overhead.
3. **One HACS integration and repository**, with both protocol backends. HACS manages one component per repository. Simply placing both current component folders in one repository is not a supported way to install both through one HACS entry. Agree which domain is canonical and follow a deliberate migration path: HA config entries and entity registry are domain-scoped, so names/unique IDs from `berbel_2018_ble` are not automatically transferred into `berbel`, or vice versa. Preserve old configs/options, entity names, automations and rollback; never auto-remove an unrelated installation. A domain migration needs a separately designed and owner-tested procedure.

Recommended sequence after v1.0: ask the other maintainer whether collaboration is wanted; agree supported hardware and migration policy; extract a backend contract without altering the existing 2018 wire behavior; test each physical device with its maintainer; only then choose whether to combine distributions. No unilateral PR, issue post, domain rename, dependency or code import in this branch.
