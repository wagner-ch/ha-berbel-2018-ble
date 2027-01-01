# v1.0 release readiness (B07)

Baseline: published [v0.6.0](https://github.com/wagner-ch/ha-berbel-2018-ble/releases/tag/v0.6.0), which the owner accepted on a HOOD_PER hood and merged in PR #8. The stable tag and main initially pointed at commit `3bfd71205939da54b2b4f274d9746c2f4e1f4713`. Candidate: **v1.0.0b2**, on `release/1.0.0-readiness`. v1.0.0b1 had no runtime changes and was accepted for the checks below. On 2027-01-02 the owner requested one final UI simplification: retire the three fixed one-second Dim buttons. No protocol, dimming action, slider, fan, lift or post-run behavior changes.

## Review and evidence

| Area | Result |
| --- | --- |
| Identity and upgrade | Same domain, component directory, config-entry version, device identifier, options and nine remaining entity unique IDs. b2 fake lifecycle regression covers retirement of exactly the three legacy button registry entries scoped to this config entry (including renamed entities), initial setup, reconnect, rejected unload, successful unload and reload. No write on those idle lifecycle transitions. A config entry or other integration is never removed. |
| Connection | Source review retains local BlueZ registration before connect, TX then CF subscription, session guards, one command lock, no automatic resend, disconnect before GATT close. Existing tests also cover bounded dimming stop, failed initialization, remote changes and stale sessions. Orderly cleanup may attempt a paired stop if an actively supervised dimming pulse was already started; this is not a startup/reconnect command. |
| Metadata and localization | Manifest and HACS layout, original icon, MIT notice and English translations checked. English strings updated to remove stale beta terminology, not to change command behavior. Other languages are not bundled. |
| Public package | Original source and generic icon only; no APK, decompiled Java implementation, real device address, firmware, raw private log or unrelated project's code found in the candidate tracked tree. See [Third-party notices](THIRD_PARTY_NOTICES.md) for limits of provenance review. |
| Diagnostics | Existing download redacts the configured hood MAC in the four tested colon/underscore and upper/lower-case spellings of the last error. The raw BLE payloads, timestamps, other addresses and debug logs are **not guaranteed anonymized**. Review them before sharing; no broad privacy guarantee or new redaction algorithm in this release. |
| HACS | Public, active GitHub repository; description, topics, issues, MIT license, one component, root manifest, icon, published stable tag and versioned ZIP checked. Set `hide_default_branch` to true to prevent choosing an unversioned main branch in HACS; opt-in prereleases remain supported. Owner confirmed this behavior in v1.0.0b1. Manual ZIP and tagged source are distinct installation options. |
| Compatibility | Source/API review below; no exact minimum Core version asserted and no actual HA installation in the offline test environment. The owner's HAOS USB adapter and original white Skyline Edge ceiling-lift hood (HOOD_PER, large front/rear LED effect-light panels, owner-identified) are the hardware-tested baseline, not all adapters, OSes or models. The linked catalog listing is an owner-supplied reference, not independent part-number verification. |
| Store publication | Custom HACS repository install verified historically by owner. Default-store inclusion is separate: HACS Action and Hassfest without ignored failures, then a new published release, and an eligible maintainer submission are required. No HACS default-store PR or repository setting changes here. |

## Home Assistant compatibility review

Compared with upstream HA Core **2026.12.4** (latest stable at review time). The [Bluetooth API](https://github.com/home-assistant/core/blob/2026.12.4/homeassistant/components/bluetooth/api.py) still exposes `async_scanner_devices_by_address(hass, address, connectable=True)`. The [Bluetooth manifest](https://github.com/home-assistant/core/blob/2026.12.4/homeassistant/components/bluetooth/manifest.json) supplies Bleak 3.0.2 and dbus-fast 5.2.0. Bleak's [client](https://github.com/hbldh/bleak/blob/v3.0.2/bleak/__init__.py) still has awaitable connect/disconnect and notification/write methods, with `is_connected` and `services` as properties. Its [BlueZ scanner](https://github.com/hbldh/bleak/blob/v3.0.2/bleak/backends/bluezdbus/scanner.py) still supplies the native device path in its details.

The upstream [config entries implementation](https://github.com/home-assistant/core/blob/2026.12.4/homeassistant/config_entries.py) provides runtime data, entry background tasks, platform forwarding/unload and `OptionsFlowWithReload`. The [entity registry API](https://github.com/home-assistant/core/blob/2026.12.4/homeassistant/helpers/entity_registry.py) provides scoped entity ID lookup, retrieval and removal, used for the b2 migration. The [admin service API](https://github.com/home-assistant/core/blob/2026.12.4/homeassistant/helpers/service.py) still provides the registration helper used by this integration. These are source checks, not a complete import/load test with HA or proof of native D-Bus behavior.

Core's [Python requirement](https://github.com/home-assistant/core/blob/2026.12.4/pyproject.toml) is Python >=3.14.2. The integration source requires at least Python 3.12 syntax; CI now runs the offline suite on Python 3.12 and 3.14. This does not imply support for every HA version using those interpreters. Record the actual Core, HACS, HAOS and adapter versions in the supervised checklist. Do not set a fabricated minimum HA release or add overrides of HA's pinned Bluetooth dependencies.

HACS documentation checked for [integration requirements](https://www.hacs.xyz/docs/publish/integration/), [manifest options and version selection](https://www.hacs.xyz/docs/publish/start/), [prerelease switch](https://www.hacs.xyz/docs/use/entities/switch/) and [default-store inclusion](https://www.hacs.xyz/docs/publish/include/).

## Owner acceptance checklist — v1.0.0b1

Owner reported the following results on **2027-01-02**; GitHub CI passed for b1. These are owner observations on the original Skyline Edge hood, not certification for other hoods. Exact HA Core / HAOS / HACS versions and adapter model were not provided. The idle interruption/recovery check was explicitly not tested.

- [x] HACS update from v0.6.0 to v1.0.0b1; 12 existing entities retain their IDs and automations; no default-branch download offered; stable-only users remain on v0.6.0.
- [x] Idle restart and integration reload with all physical motion/dimming stopped; initial TX/CF arrive, no unsolicited fan, light, lift or post-run activation. Reloading options preserves per-light calibration and does not issue a control command.
- [x] Normal remote interaction: all supported controls in HA and on the remote agree for observable states. Confirmed the [usage guide](USAGE.md) regression for ordinary fan levels, each light, estimated sliders, both lift directions/stop, and manual post-run (including timer expiry).
- [ ] With the hood stationary and not dimming, check normal idle connection interruption/recovery or idle disable/enable: HA reports unavailable while disconnected, returns to current confirmed state, no automatic replays. If testing the original Android app, disable HA integration first, close the app afterward and re-enable HA. Simultaneous app connections are not promised.
- [x] Downloaded diagnostics confirmed useful. Manually remove addresses, private timestamps or other identifying data before posting any output.
- [x] Roll back through HACS to v0.6.0 and restart without deleting the entry; verify existing entities and controls, then reinstall beta if desired. Disable prereleases when returning to stable.

## Targeted follow-up — v1.0.0b2 (pending)

After b2 CI succeeds, publish the beta and install it via HACS; restart Core with the hood stationary. Keep the existing config entry. The three retired buttons are intentionally removed; the nine retained entities should retain their IDs and configuration.

- [ ] Verify **Dim cooktop light**, **Dim effect light** and **Dim ceiling light** disappear from the hood and entity registry (no unavailable remnants), while the three light entities, fan, lift buttons and post-run entities retain their IDs.
- [ ] Check the three brightness sliders and the existing `berbel_2018_ble.dim_light` action (one-second default and a supervised explicit duration) remain functional. Confirm no unsolicited control during restart. Check any dashboards/automations referencing a retired button and replace those references if necessary.
- [ ] Reload once while idle and verify the removal is idempotent and all nine retained entities still work. The prior b1 idle connection interruption/recovery check remains untested; complete it only while stationary and not dimming, or explicitly acknowledge it remains unverified before promotion. Do not deliberately disconnect during movement/dimming.

Never cause a deliberate disconnect during lift motion or active dimming. Cancel testing at unexpected physical behavior and use the physical remote. No lift-position or actual-motion feedback, physical dimming stop guarantee, measured brightness, support for all Berbel models, or Connect 2.0 automatic post-run guarantee is added by 1.0.

## Release gate

- Successful candidate CI (both Python versions), syntax check and committed-tree package validation.
- Owner completes or explicitly accepts the relevant hardware checks and remaining limitations. Any actual runtime bug demands an individually reviewed, tested correction and a new beta version before stable promotion.
- Change only the manifest version to 1.0.0 and record acceptance in documentation after owner approval. Merge, then dispatch the existing stable workflow on main with hardware acceptance confirmed.
- No tag, release, merge, default-store submission or protocol merger before owner approval. See [RELEASES.md](RELEASES.md).

A future common integration with newer hood protocols is assessed separately in [MERGER_ASSESSMENT.md](MERGER_ASSESSMENT.md). It is not a B07 feature.
