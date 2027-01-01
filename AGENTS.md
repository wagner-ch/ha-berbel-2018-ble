# AGENTS.md — Berbel 2018 BLE integration

## Mission and current baseline

Extend the native Home Assistant custom integration for Berbel 2018 hoods using small, reviewable, independently tested changes. The owner physically confirmed v0.1.0 effect-light operation from HAOS in a KVM VM using a passed-through local USB Bluetooth adapter, and reported all v0.2.0 fan acceptance tests succeeded.

Read this file, `PROTOCOL.md`, `ROADMAP.md`, the current source, and relevant tests before changing anything. Treat the protocol as an evidence ledger, not a fully validated vendor specification. Never guess command values or assume a capability present on every hood.

The owner wants native HA integration: no MQTT, no extra bridge or ESP32, no separate daemon, no MAC spoofing. Do not copy the newer physical-remote protocol into this integration.

## Repository layout (0.2.1 packaging candidate)

```text
custom_components/berbel_2018_ble/
  __init__.py          # entry lifecycle; forward platforms, start/stop connection
  config_flow.py       # one hood, MAC and optional local adapter
  const.py             # UUIDs, command constants, timeouts
  connection.py        # shared BLE session, listeners, command confirmation
  gatt.py              # local GATT primary service on BlueZ
  protocol.py          # pure binary decoding
  light.py             # effect light, push state, on/off only
  fan.py               # ordinary speed and power, push state
  diagnostics.py       # redacted runtime diagnostics
  manifest.json
  strings.json
  translations/en.json
  brand/icon.png
hacs.json
scripts/build_package.py
.github/workflows/ci.yml
tests/
  test_berbel.py       # fake BLE and HA, protocol and connection tests
  test_gatt.py         # fake D-Bus tests
  test_packaging.py    # offline HACS layout, manifest, icon and README
README.md
AGENTS.md
PROTOCOL.md
ROADMAP.md
LOCAL_DEVELOPMENT.md
```

The deployed folder is `/config/custom_components/berbel_2018_ble/`. If the owner has reorganised the repository, inspect it and adapt test paths. Do not move files, migrate packaging, or rewrite tests merely because of a layout preference. The GitHub repository is the authoritative development source. Keep the HACS-ready layout, root hacs.json and stable domain. The manual ZIP is built from committed files and is not the HACS download mechanism.

## Non-negotiable connection invariants

1. Use HA's shared Bluetooth discovery, selecting **a native BlueZ BLEDevice**. Register the local primary GATT service on the exact same `/org/bluez/hciN` adapter **before** connecting to the hood. This is the critical handshake. Do not remove, reorder, or replace it with an ordinary Bleak connection.
2. Keep the D-Bus registration alive throughout the BLE session. Subscribe to TX then CF. Do not send control commands until both initial notifications arrive and the current session is connected.
3. No commands on startup, configuration, automatic reconnect or shutdown. No speculative unlock, pairing changes, factory resets, config writes or `ConNach-` workaround. Do not directly alter D-Bus policy, restart BlueZ or reset adapters.
4. One connection per configuration entry; all entities use that shared session. The integration intentionally supports one hood. Preserve local-only selection; an ESPHome proxy cannot register this local GATT service.
5. Serialise all commands across all entities using the same lock. Check the latest confirmed state while holding the lock. A toggle must be issued at most once per operation, and only if needed. Do not retry an uncertain toggle. For now, apply the same no-automatic-retry rule to absolute commands. Never queue commands across disconnects/reconnects.
6. Treat TX as authoritative. Never set optimistic state from a write result alone. Wait for a matching notification from the same active session. When a command is unconfirmed, mark unavailable/invalidate, raise a clear HA error and reconnect with backoff; do not resend. Recheck session identity and readiness around every await where required. Ignore notifications from stale clients.
7. Prevent concurrent physical actions and avoid startup activation. Lift and dimming are deferred until their stop/limit semantics and failure modes are understood. Only the owner may conduct supervised hardware tests. Never autonomously send a lift, motor, reset or experimental hardware command.
8. Keep unloading/cancellation safe: disconnect BLE first, unregister GATT, close the D-Bus owner and stop background tasks. Keep event-loop work asynchronous; no blocking sleeps, scans or subprocesses inside HA callbacks.

## Design conventions

- Python 3.12+ as used in the original code. Use typed Python, descriptive identifiers, narrow functions and standard library where appropriate. Follow current HA entity APIs for the target version; verify official docs/source when uncertain, or ask the owner if offline.
- Keep byte parsing and encoding in the pure protocol layer; define named command constants rather than magic bytes. Preserve raw frames and handle short/unknown payloads safely.
- Keep BlueZ registration in `gatt.py`, device connection and command confirmation in `connection.py`, and presentation in entity platforms. Do not duplicate BLE sessions or state caches in entities.
- Use HA ConfigEntry runtime data, device registry identity, stable unique IDs, push updates via listeners and unsubscribe on removal. The owner explicitly approved separating this integration from newer hoods. Use domain `berbel_2018_ble` (underscore, matching folder/manifest; not `berbel` or the hyphenated repository name). Do not rename this domain again or change existing effect light unique ID. Use supported HA fan/light/cover abstractions only when semantics are established.
- Availability requires a healthy current session with fresh initial TX and CF. An unknown fan level should affect fan reporting, not make unrelated lights report false states. Capabilities and active states are different.
- Avoid new dependencies and version pins absent a demonstrated requirement; HA Bluetooth supplies Bleak/dbus-fast on the working baseline. Do not alter HA itself.
- Redact MAC addresses, D-Bus device paths, credentials and other personal data from shared logs and fixtures. Do not commit the owner's hard-coded default MAC to a public release; keep the default address blank and test with fictional MACs. Do not silently change the current installed config.
- Use log levels appropriately. Debug logs may show raw protocol hex; avoid warning spam or logging secrets.
- Keep documentation clear and update it only when requested or required by a change. Do not treat unverified model output as hardware evidence.

## Workflow for each task

1. Start from the latest reviewed main branch and a clean Git working tree; work on one task branch (e.g. `release/0.2.0` or `feature/repository-installation`). No force pushes, history rewrites, direct pushes/merges to main, or release tags without owner approval.
2. Identify scope, expected behavior, changed files, risks and tests. If the task or protocol is ambiguous, ask before implementing. Work only on the chosen task ID in ROADMAP.md, not the whole roadmap.
3. Make the smallest coherent changes. Prefer extending the existing command confirmation code without rewriting the working handshake. Do not edit unrelated files or weaken tests to make them pass.
4. Run existing and new tests using the commands below. Add tests for successful and failing operations, not just parsing. Never claim to have run a test you did not run.
5. Present a short summary, diff and test results, including workarounds, assumptions, remaining verification and exact manual steps. The owner must authorize publishing to a feature branch (as for v0.2.0); if authorized, commit only the reviewed scope and open a draft pull request. Stop for owner review before merging, deploying, tagging, or starting another task.
6. Owner deploys the branch's integration to HAOS, performs a supervised hardware check, supplies observations, and approves merge. Only then mark facts hardware-verified in PROTOCOL.md and the task done in ROADMAP.md. Software tests do not establish device behavior.

## Test commands

From the repository root, for the current layout:

```sh
python3.12 -m unittest discover -s tests -v
python3.12 -m compileall -q custom_components/berbel_2018_ble scripts
git diff --check
git status --short
```

For package validation from a committed checkout, run `python3.12 scripts/build_package.py`. CI uploads the resulting ZIP as an artifact; it does not publish releases.

Use a newer compatible interpreter if appropriate. The original archive's 15 standard-library tests pass with fakes and do not require a live HA instance or Bluetooth. Rerun tests, do not assume the count still applies. Preserve the existing fake dependencies; tests should remain offline, deterministic and not contact real hardware. If moving to a HA-specific test harness, do so in its own approved task. Add tests for any new platform and interactions with the common command path. Where a fake cannot validate actual HA API compatibility, say so explicitly.

### Minimum regression coverage for command changes

- Registration precedes connect; TX then CF subscription; startup has zero writes.
- Missing initial notification means unavailable and commands rejected.
- Exact RX UUID, byte and `response=False`; idempotent on/off and level changes.
- Confirmation only via matching TX in current session; unrelated/malformed notifications cannot confirm a command.
- Timeout/disconnect/cancellation does not reissue a command; stale session cannot confirm or affect a new session.
- Concurrent entity calls are serialised; state is read after acquiring lock.
- Physical remote updates are reflected if the hood emits TX; no command is issued in reaction.
- Stop/unload tears down resources, and listener removal is safe.

## Definition of done

Focused diff; all relevant automated tests pass; no changes to established handshake; no unverified automatic hardware actions; stable IDs and config remain compatible within the new domain; document the one-time domain migration; documentation distinguishes source-derived from hardware-confirmed; manual HAOS acceptance performed and recorded by owner before merging a hardware-facing feature.

## Boundaries for coding agents

No credentials in prompts or repository. Never request personal access tokens, root passwords or HA tokens. Do not access live HA, deploy, execute Bluetooth commands, or modify GitHub/HA settings without an explicit request and owner supervision. Do not modify these instructions except when explicitly requested. Ask first if additional files, dependencies or scope are needed.

## Version gates

- B02-A/B are accepted: owner reports all v0.2.0 tests succeeded. Only the tested hood is confirmed; 05 and additional after-run/configuration semantics remain unverified. Never send 05 without supervised owner-approved investigation.
- B02-P is a packaging-only v0.2.1 candidate on `feature/repository-installation`. Keep source behavior unchanged. After owner approves merge, verify actual HACS install/update; only then mark it done or begin B03. No release tags, release publication or automatic deployment without approval.
- In every task, review the actual source and diff, rerun tests, state limitations, then stop. Use the existing command lock and session guard for every control; never bypass using a second Bleak client.
