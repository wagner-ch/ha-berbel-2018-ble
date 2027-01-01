# Incremental development roadmap

Current baseline: **v0.6.0 published stable after owner acceptance of post-run controls. B07 is the v1.0.0 release-readiness milestone; v1.0.0b2 was accepted by the owner; v1.0.0 is ready for merge and stable publication, not yet published.** Each task is a separate branch/review. Only execute the task that the owner explicitly requests next; do not implement everything at once. See AGENTS.md and PROTOCOL.md for safety, architecture and evidence rules.

| Task | Target | Status | Outcome |
|---|---|---|---|
| B01 | v0.1.0 | Done | Native GATT handshake; effect light |
| B02 | v0.2.0 | Done; owner reports all tests succeeded | Fan on/off and ordinary speed control |
| B02-P | v0.2.1 | Done; owner reports installation worked | GitHub release packaging, HACS-ready layout and Home Assistant installation/setup links |
| B03 | v0.3.0 | Done; owner reports fully functional and stable | Cooktop and ceiling lights |
| B04 | v0.4.0 | Done; owner accepted v0.4.0b5; v0.4.0 published | Three dimmable lights |
| B05 | v0.5.0 | Done; owner accepted v0.5.0b3; v0.5.0 merged and published | Lift |
| B06 | v0.6.0 | Done; owner accepted v0.6.0b1; v0.6.0 merged and published | Manual post-run button and activity sensor |
| B07 | v1.0.0 | Done; b2 accepted, stable publication pending | Release readiness, compatibility documentation and packaging review |

Version numbers are targets, not automatic tag instructions. B04/B05 may expose more limited controls or be delayed if the protocol cannot support the desired semantics. Do not mark done solely because code compiles.

## B01 — Working baseline (done)

- Local GATT service and correct adapter selection; persistent BLE; TX/CF; no writes at startup; confirmed effect light.
- 15 original unit tests pass; owner reports installation worked on HAOS. Retain all behaviors.
- Owner should commit the source as delivered and tag `v0.1.0` before subsequent work. Save the original working archive for rollback.

## B02 — Fan control (0.2.0, accepted)

The owner requested a separate integration domain to avoid collision with newer Berbel hoods: `berbel_2018_ble` is the permanent domain and installed directory (HA domains use underscores). The candidate corrects all folder/domain/test references. The original `berbel` test needs one-time setup as a new integration; existing config entries are not auto-migrated. Review the installation and migration guide in USAGE.md before upgrading. No unrelated integration should be removed.

**Goal:** Add a native Home Assistant fan entity under the same device, with fan on/off and ordinary discrete speed control, using notification-confirmed TX level. No lights or lift changes. Treat the off byte and speed mapping as provisional until accepted on hardware; guard the feature with review and do not deploy automatically.

### B02-A — Offline implementation

Branch: `release/0.2.0`.

1. Inspect baseline files and tests. Add named RX bytes 01–04 and candidate off 00 with explicit evidence notes. Avoid duplicating protocol UUIDs.
2. Generalise the existing effect command's shared lock and TX confirmation only as much as necessary to add a fan-level command method. No new connection or separate lock. Retain exactly one write at most, current-session checks, failure invalidation and no automatic resend. Validate input: only levels 0–4; no unknown command fallback to zero. A valid same-level request is a no-op.
3. Add `fan.py` and forward `Platform.FAN` from the existing config entry. Use a standard percentage-capable fan entity, stable address-based unique ID (e.g. `<address>_fan`), same device identifier as the effect light, push updates, no polling. Keep effect entity unchanged.
4. Proposed ordinary speed mapping: four steps, 25/50/75/100%. Map requested 1–25% → level 1, 26–50 → 2, 51–75 → 3, 76–100 → 4; 0% → candidate off. Reject invalid/out-of-range input. Map received 1–4 to 25/50/75/100 and 0 to off/0%. If TX reports 5, show fan on and 100% as a saturated display with a raw `fan_level` attribute of 5; do not describe it as level 4 or let an unchanged 100% command silently downgrade it without documenting the behavior. On explicit speed set to 100%, level 4 is intended. Do not issue 05 or expose a boost preset until verified separately. If TX level is reserved/unknown, fan state is unavailable; unrelated lights stay available. Treat this policy as provisional until the owner chooses how to expose level 5.
5. Turn-on without explicit percentage: restore latest **observed** valid ordinary nonzero level in memory within the running integration, falling back to level 1; do not restore power on startup. If already on, a plain turn-on should be a no-op. Turn-off requests 00 only when fan is not already off. Do not imply this command controls total hood power or overrides after-run.
6. States must follow TX from device or remote, not local assumptions. Do not report the desired level as current before confirmation. If confirmation misses (including an actual after-run state instead of off), do not resend; explain error and reconnect. Do not auto-send additional commands to cancel after-run.
7. Update README with manual instructions for the provisional fan entity and test status. Do not bump/tag a released version or mark protocol as verified before owner acceptance.

**Automated acceptance:** existing tests still pass. New tests include exact bytes with response=False; all mapping boundaries; idempotence; unknown fan level; no command before init; same-device identity and power/percentage semantics; command serialization against effect light; unrelated TX doesn't confirm; malformed packets ignored; timeout, disconnect and cancellation don't resend; physical/remote TX drives observed state; no effect regressions. Use fakes, not hardware. If HA entity behavior cannot be validated with existing tests, say so and add focused tests with minimal stubs or ask for approval to add a HA test harness.

### B02-B — Owner hardware acceptance (done)

Owner reported that all tests succeeded before requesting B02-P. This records the overall acceptance, not raw TX captures or behavior with other hood configurations. The checklist below is retained for regression testing.

Deploy only the reviewed test branch to HAOS after saving the known-good component directory. Close other smartphone clients if necessary. Keep the physical hood in view and lift area clear. Test normal fan levels individually, wait for confirmed TX after each request.

| Step | Expected candidate outcome | Record |
|---|---|---|
| Start HA with fan off | No write; actual off state | TX/CF, fan state |
| Set 25% | level 1, physical low speed | Before/after TX + physical result |
| Set 50%, 75%, 100%, one at a time | levels 2, 3, 4 | Same per level |
| Repeat current setting | No write | Log |
| Press physical remote to change level | TX and UI follow without extra writes | TX/UI |
| Request fan off | Candidate 00; observe actual fan/after-run | TX and result |
| Restart/reload while fan is on/off | No unsolicited command; state restored from TX | Log |
| Toggle effect light | Existing effect entity still works | TX/UI |

If any action fails, stop and capture diagnostics; do not send escalating guesses. Verify off semantics before release; if 00 is not a valid off command, recover by the standard physical remote and revise protocol with evidence. The owner must explicitly approve any exploratory action for 05 after ordinary levels are proven. Only mark commands verified using observed physical result + TX. If off remains unresolved, do not release an apparently working on/off entity with false behavior.

## B02-P — Install from the repository (immediately after accepted fan control)

**Goal:** make the integration easy to install and update, before implementing more device functions. GitHub repository `wagner-ch/ha-berbel-2018-ble` is now the development/distribution source. No GitLab mirror is necessary. Begin only after B02 is hardware-accepted; keep this packaging-only and preserve the new domain and runtime behavior.

Proposed branch: `feature/repository-installation`. Target release: v0.2.1.

### B02-P-A — Package preparation (done)

1. Move the package to `custom_components/berbel_2018_ble/` using Git moves; update test paths, agent docs and README. Keep domain `berbel_2018_ble`. One integration per repo; all runtime files including translations go in this folder.
2. Check current HACS integration requirements at https://www.hacs.xyz/docs/publish/integration/ and https://www.hacs.xyz/docs/publish/start/. Add root `hacs.json`, required manifest documentation/issue tracker URLs and owner-approved codeowners. Keep the MAC default blank and use only original/authorized brand assets if needed. Avoid inventing minimum HA version or requirements.
3. Add a GitHub Actions workflow for the standard-library tests, syntax checks and package validation. Prepare a downloadable ZIP of the runtime tree for manual install/rollback; version must match manifest. Owner approves publication/tag; no secrets or unredacted logs.
4. README: separate installation, setup, updates, troubleshooting; use real repository link. Include HACS custom repository installation badge:

   ```markdown
   [![Install Berbel via HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=wagner-ch&repository=ha-berbel-2018-ble&category=integration)
   ```

   It opens the repository in HACS (must already be installed); the user confirms download and restarts HA. Preserve the setup badge for after installation:

   ```markdown
   [![Add Berbel to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=berbel_2018_ble)
   ```

   No default-store submission needed at this stage. Manual installation may use the release ZIP; document backup and upgrade without deleting config entries of the new domain.
5. Tests: existing tests pass after move and ZIP has correct runtime path/version; owner validates HACS repository recognition, fresh install, setup and update, preserving existing new-domain IDs/config and effect/fan behavior. No release tag, merge, or deployment without approval.

**Candidate result:** The v0.2.1 packaging branch uses normal HACS repository-tree downloads (no ZIP-release flag); the CI workflow builds a separate versioned ZIP for manual installation. HACS registration normally uses the default branch; it must contain the new layout before the README installation button can be tested there. A versioned GitHub release may be published only after owner approval. The existing v0.1.0 prerelease is obsolete for HACS. No minimum HA version is asserted without evidence. The repository has an original generic icon, not vendor branding. Default-catalogue submission is outside this task.

**B02-P-B — Owner installation acceptance (done):** The owner reports installation worked and requested B03. Original regression checklist: first inspect the branch and CI ZIP; when the owner approves merging, test adding the custom repository, downloading the packaged version, restarting and configuring (fresh installation) or retaining the existing entry (upgrade). Confirm unique IDs and fan/effect behavior remain unchanged. Mark B02-P done only after this check.

**Historical prompt after B02-B acceptance:**

> Implement only B02-P-A from ROADMAP.md on a new packaging branch. Preserve existing behavior and IDs. Prepare HACS-compatible layout, metadata, GitHub Actions tests/ZIP validation and README buttons. Run tests and validate packaging. Publish a candidate branch/draft PR only when authorized; stop before release, merge, deploy or B03.

## B03 — Other lights (0.3.0 accepted)

Add cooktop (`09`, TX bit 3) and ceiling/ambience (`0d`, TX bit 19). The user's three lights are cooktop, normal/effect and ceiling/ambience; confirm labels and actual fixture behavior. Use existing common toggle helper and per-light confirmed state, not independent BLE clients or duplicated lock. Keep stable effect unique ID. Use known CF capability bits to avoid claiming optional light functionality when unsupported; ask about device-specific flags if inconsistent. Cooktop has no explicit existence bit in supplied CF. Expose on/off only initially.

**Candidate branch:** `release/0.3.0`. Generic on/off entity uses the existing command confirmation helper and lock. Cooktop is always registered (no CF presence flag); existing effect remains registered with its unchanged ID and is available when supported. Ceiling is added once when a ready session reports its CF capability. Unsupported commands are rejected before writes; capability changes during queued actions are checked under the shared lock. Neither dimming nor lift is added.

**Owner acceptance (done):** The owner reported v0.3.0 fully functional and stable after merging PR #3. This records overall acceptance, not individual raw frames or dimming behavior. The following checklist is retained for regression: install the candidate and restart HA without removing the config entry. Check all three lights appear as appropriate, and their physical labels match the entities. Toggle each separately on/off; confirm independent TX state, no effects on other lights or fan, redundant requests cause no write, physical remote changes update HA, and reload/reconnect causes no unsolicited action. Record observations or redacted diagnostics before marking 09/0d verified. If behavior or a capability is inconsistent, stop and investigate with the owner rather than guessing.

**Additional release preparation:** owner requested a permissive open-source license and repository topics; use MIT with notices and preserve it in the runtime package. The provenance review is documented in THIRD_PARTY_NOTICES.md. No proprietary app code, vendor artwork, other integration code or dependencies are redistributed. Do not rewrite prior history or release tags without explicit approval.

## B03-P — Install updates and test prereleases through HACS

The owner reported v0.3.0 fully functional and stable after the earlier update investigation. Keep v0.3.0 stable. See [RELEASES.md](RELEASES.md) for the version policy. Use HACS's existing update entity and opt-in prerelease switch, not a second integration or an in-process downloader.

- Add an explicitly dispatched release workflow, validated beta/stable manifest versions, tests and user documentation. No runtime changes and no automatic publication on merge.
- Beta may be published from a reviewed feature branch; stable only from main, with explicit hardware acceptance and full offline checks. Preserve existing tags and release assets.
- The owner verifies HACS update detection, beta installation and return to stable, Core restart, stable entity identity and normal fan/effect behavior. B03 physical acceptance has since been reported; beta-channel regression testing remains separate. No new release or tag is published without approval.

## B04 — Dimming (done; owner accepted)

Target v0.4.0. Branch `feature/b04-dimming-feedback` (PR #6). v0.4.0b2 read-only captures completed; v0.4.0b3 short start/stop tests were accepted on the owner's hood. v0.4.0b4 relative buttons/action were accepted. The owner subsequently confirmed that the v0.4.0b5 estimated brightness sliders work perfectly in HA. B04 is complete on the tested hood; the owner merged PR #6 and published v0.4.0. This is acceptance of the estimated control implementation, not proof of actual brightness feedback or fail-safe stop on disconnect.

### B04-A — Supervised evidence collection

The existing Android delegate provides three start/stop pairs (see PROTOCOL.md), not an absolute level or direction command. Confirm the original remote/app operation and collect raw notifications before deciding on a HA implementation.

1. With v0.3.0 running normally, open the Berbel integration's three-dot menu in HA and enable debug logging. Download integration diagnostics before testing (initial TX, CF and capabilities). Keep the hood in view and lift area clear; use only the ordinary light buttons on the original remote.
2. Select one light at a time: cooktop, normal/effect, ceiling/ambience. Turn it on at its current brightness, then hold its ordinary dimmer button briefly (about one second) and release. Record whether it dims, whether it stops immediately on release, and whether held brightness stays stable. Repeat one short hold and note whether the direction reverses, continues or cycles. Use the existing remote's normal operation only; stop if unexpected behavior occurs.
3. If the owner knows the ordinary dimmer operation at a limit, report whether it stops, reverses or wraps there. Record whether normal off/on restores the previous level. Do not deliberately interrupt the BLE session mid-ramp or send test bytes to discover the failure behavior; first establish that behavior from app source, normal observations or a separately approved supervised test.
4. Record which light was tested, approximate initial/final brightness (descriptive, not an asserted measured percentage), start/release timestamps, direction and physical result. Note whether HA's on/off state changed even though the lamp stayed lit. Download diagnostics again and disable debug logging to download the log. Redact MAC addresses, D-Bus device paths and other personal data before sharing; preserve timestamps and full raw TX/CF hex. The existing debug logger records all valid TX/CF payload bytes, including extra bytes. Absence of notifications during dimming is an important observation, not proof there is no feedback elsewhere.
5. If useful, repeat using the original Android app, temporarily disabling the HA integration first so the two clients do not compete. Confirm whether the app exposes a slider, repeats start/stop on touch down/up/cancel, uses a timer, or reports current brightness. Ask the owner for the relevant app-UI event-handler excerpts (e.g. MainActivity.java, including dimmer touch/click handling); do not add decompiled app code to the repository. Re-enable HA afterwards. Do not infer app behavior from command strings alone.
6. If actual brightness feedback is absent from TX/CF, discuss an explicit opt-in passive probe of the two unknown 2018 characteristics on the existing local GATT session. Only with separate owner approval: read their values and/or subscribe to notifications without writing to the characteristic values, keep all raw data opaque, limit capture, isolate probe failures from normal operation, and unsubscribe on teardown. No extra BLE client or automatic commands. If not authorized, defer the probe.

**2027-01-01 owner observations:** release stops immediately, the next hold reverses direction, and switching off/on appears to restore full brightness. Continuous hold automatically reverses the direction at both brightness limits, so holding longer is not a reliable way to reach a known endpoint. The owner clarified that the supplied log covers cooktop dimming first and effect/normal dimming later, not ceiling dimming. The 14 TX frames contain only three distinct values, with changes limited to the known cooktop/effect on/off flags; no brightness field changes or CF frames were observed. See PROTOCOL.md for the aggregate and limitations. The physical remote behavior is established as reported; actual BLE smartphone dim start/stop and disconnect behavior remain unverified. The owner subsequently approved an opt-in diagnostic probe of the two unknown characteristics.

Record per-light observations (including lack of change):

| Light | First hold: direction / released stop? | Second hold: direction / released stop? | Limit & off/on memory | TX/CF changed? |
|---|---|---|---|---|
| Cooktop | Release stops (owner report) | Reverse on next hold | Approx. 8–9s max to min; reverses at endpoints | v0.4.0b2: no brightness feedback |
| Normal/effect | Release stops (owner report) | Reverse on next hold | Approx. 8–9s max to min; reverses at endpoints | v0.4.0b2: no brightness feedback |
| Ceiling/ambience | Release stops (owner report) | Reverse on next hold | Approx. 8–9s max to min; reverses at endpoints | v0.4.0b2: no brightness feedback |

### B04-A2 — Approved diagnostic beta (v0.4.0b2)

- Use the manually invoked administrator action `berbel_2018_ble.capture_dimming_diagnostics` on a ready local session. No startup or reconnect probe, extra client, RX writes, unknown characteristic value writes, or configuration commands. BLE notify enable/disable may configure CCCDs.
- Observe the two UUIDs in PROTOCOL.md for 60 seconds, using bounded periodic reads and notifications plus the existing TX/CF stream. Serialize individual GATT operations with the existing command lock; no lock during the waiting period. Keep values opaque and return the most recent bounded capture through integration diagnostics. Track errors without logging private paths; stop on session end, attempt unsubscribe before disconnect, and report cleanup failures without retrying capture automatically.
- Owner publishes the beta via the reviewed branch workflow and tests one physical-remote light at a time, following the USAGE.md procedure. Download each capture before starting another. Record events/times, brightness behavior and whether normal controls continue to function. A successful software test is not evidence that the extra characteristics carry brightness.
- Owner completed three 60-second captures (68, 67, 64 events, no errors/drops). No brightness change in TX/CF; both unknown values were always 00. See PROTOCOL.md for the aggregate. Feedback investigation is complete for these tests; no absolute brightness feedback has been established. No B04-B control implementation or stable release unless actual feedback/stop semantics are established and separately approved.

### B04-A3 — Owner-approved supervised start/stop beta (v0.4.0b3)

- Expose only the admin test action `berbel_2018_ble.test_dimming_pulse`. Require explicit supervised confirmation, a ready current session, an already-on supported light and a duration from 0.5, 1 or 2 seconds. Ceiling CF establishes presence, not a separate dimmer flag; its actual remote dimmer is owner-observed. No normal dimming entities, automations, brightness or direction commands.
- Use only the three source pairs in PROTOCOL.md, one start and one paired-stop attempt, with a host deadline measured from start submission and a bounded stop write. Reject simultaneous tests/diagnostic capture or busy lock; use the existing shared lock for the entire pulse. Stop early on interruption, capability/light-off change or orderly unload if the original client is still linked; never retry or send stop to another session. No startup or reconnect activation.
- If start/stop delivery is uncertain, invalidate the original session, block any new experimental pulse until explicit reload after owner verifies the physical lamp, and report a clear error. No claim that a write submission confirms actual stop. Do not deliberately disconnect mid-ramp to test failure; observe only normal short pulses under supervision.
- Follow the USAGE.md hardware checklist per light. Start at 0.5s, check visible dimming, direction, stable brightness after stop, other lights/fan unchanged. Try 1s or 2s only if the previous test has physically stopped. Record logs and `last_dimming_test` in downloaded diagnostics. Stop testing if a lamp keeps ramping; use its ordinary remote or switch it off. A successful software test does not establish hardware acceptance.
- Owner confirmed cooktop 0.5s almost imperceptible, 1s noticeable, next pulse reverses, brightness stable after stop; confirmed effect and ceiling worked and stopped reliably. Diagnostics confirm cooktop and ceiling start/stop submissions; effect acceptance is owner-observed. Normal short pulses are hardware-accepted on this hood. Lost-link stop remains unverifiable; the owner explicitly approved relative beta controls with that limitation.

### B04-B — Owner-approved relative beta (v0.4.0b4)

- Provide one native Dim button per supported light (fixed 1-second pulse, stable address/channel IDs, shared existing device identity). Create from CF capabilities after initialization; button unavailable if light is off or pulse testing is blocked by uncertain delivery. Ceiling presence is not a universal dimmer flag, but this owner's ceiling dimmer has been tested. Existing lights stay ONOFF and fan/ID/config behavior is unchanged.
- Add explicit `berbel_2018_ble.dim_light` action with light and optional whole-second duration 1–8 inclusive (default 1), retaining the older short test action. Reuse the same bounded pulse implementation and lock. No queueing or retries, actual direction decided by hood. Start-write stall capped at 2s despite a longer duration; host deadline includes write time; stop attempt bounded. A same-light HA off request signals early stop, then follows the normal confirmed toggle path if the session remains ready.
- At b4 preparation time only short pulses had hardware acceptance; the owner subsequently accepted b4 normal operation and an approximately eight-second full-range hold. Test each Dim button, off/on availability, 1–8s action progressively and early same-light off while in view of the hood. Observe physical stable brightness after each pulse. No automation/unattended use or intentional disconnection. Read `last_dimming_pulse` in diagnostics; writes submitted is not physical stop feedback. Recover through the physical remote if uncertain, then reload before further dimming.
- Preserve the original b2 evidence and b3 test action. No stable publication without explicit acceptance and assessment of the lost-link limitation. This b4 stage did not include a brightness slider or lift changes; the explicitly estimated slider follows in B04-C.

### B04-C — Owner-requested estimated brightness slider (v0.4.0b5, accepted)

- Owner confirmed off/on restores level 9 and first direction down; a long press from off only turns on. Maintain independent per-light estimates (fractional internally, levels 1–9 in HA), reset only on observed off/on, do not persist unknown brightness across sessions. Model time and endpoint reflection; no physical feedback. Relative buttons/actions update the same model.
- HA brightness capability gated by CF; use existing entity IDs, standard 1–255 brightness mapping and per-light sweep options (8s default, 6–8s range; no pulse beyond 8s).
- Serialize an explicit brightness operation (confirmed on if off, optional settling pause, one or two bounded pulses with a cancellable gap) under the existing lock and session guard. No auto power-cycle, resend or queue across reconnect. Unknown brightness while on requires explicit off/on; interrupted pulses invalidate estimate. Retain all b4 stop limits and recovery.
- Test all nine levels/directions, timing correction, endpoint reversal, per-light state/capability, off/unknown/reconnect, no startup actions, cancellation during a pulse or gap, and fan/light regressions; test actual sliders on the owner's hood as in README.md.
- Report precisely that brightness is estimated and can drift after manual dimming/latency; stop still cannot be guaranteed on lost link. No stable publication without owner acceptance of the slider and failure limitations.

### B04 stable acceptance (complete; published)

- The owner accepted normal BLE dimming in b3 and b4, including stable brightness after stop, an approximately eight-second traversal and the acknowledged lost-link stop limitation.
- The owner installed v0.4.0b5, located the brightness controls in the existing light entity details and reported that they work perfectly. This is the owner's overall hardware acceptance, not independent documentation of every individual test sequence or timing measurement.
- The accepted b5 implementation passed 99 automated tests, including the nine-level model, direction correction, serialization, interruption and regressions. Brightness remains a timer-based estimate; physical-remote dimming while on is not observable. Off/on recalibrates; lost BLE connection may prevent stop. Do not claim physical brightness feedback or a guaranteed fail-safe.
- Promote the accepted b5 implementation as v0.4.0 with no runtime changes. The owner merged PR #6 and published the stable v0.4.0 release. The supervised hardware checklist remains available for regression checks and compatibility testing on other models.
- B05 is a separate task, now explicitly authorized by the owner; no lift implementation or testing is part of B04.

## B05 — Lift (evidence and human supervision first)

Target v0.5.0. Branch `feature/b05-lift-control`, based on published v0.4.0. B05 is complete for normal operation on the tested hood; owner merged PR #7 and published v0.5.0.

### B05-A — Owner observations and passive verification (v0.5.0b1)

Complete for direction-selection semantics on the owner's hood. The physical remote stops on repeated same-direction presses during motion and reverses on opposite-direction presses. The passive TX capture establishes that bits 7–8 represent a direction latch, not motor motion: they can remain set after reaching the lower endpoint. See PROTOCOL.md B05 for anonymized frames. CF bit 3 indicates lift support. No position or endpoint signal, upper endpoint TX sequence or lost-link motor behavior is established.

### B05-B — Supervised BLE command validation (v0.5.0b2)

Expose only the admin test action `berbel_2018_ble.test_lift_command` with explicit `supervised: true`. Use the source-derived up/down bytes (0a/0b) and the existing shared lock and current-session notification confirmation. Up/down requests already selected are no-ops; stop sends the currently selected direction's byte to clear its latch. Reject no selection for stop, reserved selection, missing CF lift capability, unready session and busy state. A failed or unconfirmed write is never retried; block further lift tests until the owner checks the hood and reloads. No commands on startup, disconnect, reconnect or unload.

**Acceptance:** Follow README's supervised hardware regression checklist. Record physical response, matching TX selection, same-direction stop (both ways), reversals, and normal endpoint behavior. Keep the movement area clear and physical remote available. Do not deliberately disconnect or obstruct the lift. Do not proceed if stop fails or the motor behaves unexpectedly. Existing fan/light/dimming operations must remain functional. Owner accepted normal BLE operation in v0.5.0b2: both directions, physical stop, reversal, repeated same-direction request without change, slowing approximately 5–10 cm before either calibrated endpoint, and autonomous stop at both endpoints. No new TX traces or lost-link tests were supplied; the 109 offline tests passed. B05-B is complete for the tested hood.

### B05-C — Native buttons (v0.5.0b3)

Add Lift up / Lift down / Lift stop buttons to the existing device, created once when initialized CF reports lift support. Reuse the hardware-accepted b2 command path, preserving the supervised test action, direction latch, no-op for repeated direction, shared lock, same-session TX confirmation and uncertainty block. Stop is available only when a direction is selected; all controls are unavailable for missing capability, disconnected/unready or reserved selection, or uncertain commands. A busy request is rejected; the normal physical remote remains the fallback. No new position estimate, cover state, movement sensor, autonomous timed travel, retry or automatic stop. Existing diagnostics show the selected direction rather than physical movement.

**Acceptance:** The owner installed v0.5.0b3, reported that the lift buttons work perfectly, and requested promotion to stable v0.5.0. This is overall normal-operation hardware acceptance on the owner's hood, not a separate trace for every regression case. The 115 offline tests passed for b3. Preserve the USAGE.md supervised regression checklist for future upgrades and other hoods. Unknown physical movement, position, endpoint feedback and disconnect-stop behavior remain documented limits. Stable promotion changes only documentation and manifest version, not runtime implementation.

## B06 — Manual post-run (done)

### B06-A — Manual post-run (v0.6.0b1)

Branch `feature/b06-post-run`, based on published v0.5.0. The owner prioritized manual post-run. Source resources confirm RX 06 and passive logs verify TX bit 5, fan level 1 during the timer and automatic off after approximately 10 minutes. No fixed timer or remaining time is established. CF bit 6 is automatic post-run configuration, not manual support. See PROTOCOL.md B06.

Add Start post-run button (only on a ready session with ordinary level 1–4 and inactive post-run) and Post-run active binary sensor (current confirmed TX bit, independent of fan level and activation source). Read latest state under the shared lock, send once and confirm via fresh TX, no retry. Already-active requests are no-ops; no writes when fan is off or unknown. Preserve normal fan, light, dimming and lift controls. No configuration writes, timer emulation or guessed cancel command.

**Owner acceptance:** The owner tested v0.6.0b1 and reported that post-run works. The physical remote's timer indicator lights when post-run is started from HA, and physical-remote activation toggles the HA status. The owner requested stable v0.6.0, then merged PR #8 and published it. No new TX traces, per-speed timing data or Connect 2.0 off-transition result were supplied. Normal-operation acceptance is recorded for the tested hood. All 122 offline tests passed for b1. Stable promotion changes only documentation and manifest version; no feature or runtime code changes. Retain the supervised regression checklist in USAGE.md.

## B07 — v1.0.0 release readiness (complete; publication pending)

Branch `release/1.0.0-readiness`, based on published v0.6.0. Owner authorized B07 after merging and releasing v0.6.0. Preserve the accepted control paths, existing domain, config and retained entity identities. Candidate v1.0.0b1 contained metadata/documentation, HACS version-selection policy, additional regression tests and expanded Python CI, with no runtime changes. On 2027-01-02 the owner confirmed the b1 HACS upgrade/rollback, idle restart/reload, remote and control regression (including post-run expiry), and diagnostics. Normal idle connection interruption/recovery was not tested. See [release readiness](RELEASE_READINESS.md). Owner requested removal of only the three fixed one-second dim buttons before stable 1.0.0; v1.0.0b2 implements scoped registry cleanup, retaining the nine other entities and the exact existing dimming action and slider control path.

- Release/compatibility, lifecycle, licensing, diagnostics and HACS review recorded in [RELEASE_READINESS.md](RELEASE_READINESS.md). Review limitations and owner acceptance checklist there. No untested HA minimum or broad hardware compatibility claim.
- Automated tests cover complete fake lifecycle/reconnect/reload, stable entity identities and target MAC redaction in addition to prior command safety regressions. Real HAOS update/restart, control, remote and rollback acceptance are recorded for b1. The owner confirmed the nine entities and dimming controls in b2 on 2027-01-02 and requested promotion to v1.0.0. The b1 idle interruption/recovery check and specific b2 reload results remain unverified on hardware.
- Default HACS store submission remains separate, requiring official validation and owner approval.
- The owner also requested feasibility review of the newer-hood integration; see [MERGER_ASSESSMENT.md](MERGER_ASSESSMENT.md). A common backend architecture is possible; separate protocol implementations and deliberate migration are required. No merger in v1.0.
- Promote the accepted candidate to 1.0.0 with version and release documentation only; owner merges and publishes. Any necessary runtime correction must be separately reviewed and approved, then tested in a new beta before stable publication.

### Deferred ideas (after v1.0; not scheduled)

Read-only filter saturation status (TX bits 4 and 11), optional recirculation and other mode features may be considered later in separate, explicitly requested tasks. Maintenance resets, factory reset, configuration curve/lift changes and auto learning remain excluded unless specifically requested and verified. Do not implement these ideas during release readiness.

## Fan task prompt (historical; for review/fixes only)

> Read AGENTS.md, PROTOCOL.md and ROADMAP.md. Implement **only B02-A** on the current feature branch. First inspect the relevant code and tests and outline the minimal changes, mapping policy and uncertainty around off (00) and level 5. Wait for my approval. After approval, implement native fan power and ordinary speed control using the existing shared connection and notification-confirmed command lock. Keep the successful local GATT handshake and existing effect light unchanged. Add regression tests and run the full suite. Do not connect to real hardware, deploy, push, tag or merge. Report changed files, test results and B02-B manual verification steps. Stop before any other task.
