# Incremental development roadmap

Current baseline: **v0.1.0, hardware confirmed by owner** (initialization + effect light). Each task is a separate branch/review. Only execute the task that the owner explicitly requests next; do not implement everything at once. See AGENTS.md and PROTOCOL.md for safety, architecture and evidence rules.

| Task | Target | Status | Outcome |
|---|---|---|---|
| B01 | v0.1.0 | Done | Native GATT handshake; effect light |
| B02 | v0.2.0 | In progress | Fan on/off and ordinary speed control |
| B02-P | v0.2.1 | Next after B02 | GitLab release packaging, HACS-ready layout and Home Assistant installation/setup links |
| B03 | v0.3.0 | Planned | Cooktop and ceiling lights |
| B04 | v0.4.0 | Blocked on protocol evidence | Three dimmable lights |
| B05 | v0.5.0 | Blocked on supervised safety verification | Lift |
| B06 | v0.6.0 | Planned | Read-only filter status and optional mode features |
| B07 | v1.0.0 | Planned | Release readiness, broader compatibility and optional HACS default-store listing |

Version numbers are targets, not automatic tag instructions. B04/B05 may expose more limited controls or be delayed if the protocol cannot support the desired semantics. Do not mark done solely because code compiles.

## B01 — Working baseline (done)

- Local GATT service and correct adapter selection; persistent BLE; TX/CF; no writes at startup; confirmed effect light.
- 15 original unit tests pass; owner reports installation worked on HAOS. Retain all behaviors.
- Owner should commit the source as delivered and tag `v0.1.0` before subsequent work. Save the original working archive for rollback.

## B02 — Fan control (first implementation)

**Goal:** Add a native Home Assistant fan entity under the same device, with fan on/off and ordinary discrete speed control, using notification-confirmed TX level. No lights or lift changes. Treat the off byte and speed mapping as provisional until accepted on hardware; guard the feature with review and do not deploy automatically.

### B02-A — Offline implementation

Proposed branch: `feature/fan-control`.

1. Inspect baseline files and tests. Add named RX bytes 01–04 and candidate off 00 with explicit evidence notes. Avoid duplicating protocol UUIDs.
2. Generalise the existing effect command's shared lock and TX confirmation only as much as necessary to add a fan-level command method. No new connection or separate lock. Retain exactly one write at most, current-session checks, failure invalidation and no automatic resend. Validate input: only levels 0–4; no unknown command fallback to zero. A valid same-level request is a no-op.
3. Add `fan.py` and forward `Platform.FAN` from the existing config entry. Use a standard percentage-capable fan entity, stable address-based unique ID (e.g. `<address>_fan`), same device identifier as the effect light, push updates, no polling. Keep effect entity unchanged.
4. Proposed ordinary speed mapping: four steps, 25/50/75/100%. Map requested 1–25% → level 1, 26–50 → 2, 51–75 → 3, 76–100 → 4; 0% → candidate off. Reject invalid/out-of-range input. Map received 1–4 to 25/50/75/100 and 0 to off/0%. If TX reports 5, show fan on and 100% as a saturated display with a raw `fan_level` attribute of 5; do not describe it as level 4 or let an unchanged 100% command silently downgrade it without documenting the behavior. On explicit speed set to 100%, level 4 is intended. Do not issue 05 or expose a boost preset until verified separately. If TX level is reserved/unknown, fan state is unavailable; unrelated lights stay available. Treat this policy as provisional until the owner chooses how to expose level 5.
5. Turn-on without explicit percentage: restore latest **observed** valid ordinary nonzero level in memory within the running integration, falling back to level 1; do not restore power on startup. If already on, a plain turn-on should be a no-op. Turn-off requests 00 only when fan is not already off. Do not imply this command controls total hood power or overrides after-run.
6. States must follow TX from device or remote, not local assumptions. Do not report the desired level as current before confirmation. If confirmation misses (including an actual after-run state instead of off), do not resend; explain error and reconnect. Do not auto-send additional commands to cancel after-run.
7. Update README with manual instructions for the provisional fan entity and test status. Do not bump/tag a released version or mark protocol as verified before owner acceptance.

**Automated acceptance:** existing tests still pass. New tests include exact bytes with response=False; all mapping boundaries; idempotence; unknown fan level; no command before init; same-device identity and power/percentage semantics; command serialization against effect light; unrelated TX doesn't confirm; malformed packets ignored; timeout, disconnect and cancellation don't resend; physical/remote TX drives observed state; no effect regressions. Use fakes, not hardware. If HA entity behavior cannot be validated with existing tests, say so and add focused tests with minimal stubs or ask for approval to add a HA test harness.

### B02-B — Owner hardware acceptance (before merge)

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

**Goal:** make the integration easy to install and update, before implementing more device functions. GitLab.com remains the authoritative source repository. This is a separate, packaging-only change; do not modify BLE logic, protocol, lifecycle, fan/light behavior, stable unique IDs or existing HA config entry domain. Begin only after B02 is reviewed and hardware-accepted.

Proposed branch: `feature/repository-installation`. Target release: v0.2.1.

### Choose the distribution route before publishing

Current official HACS documentation says GitLab and other non-GitHub providers are not supported: https://www.hacs.xyz/docs/faq/other_git_providers/. A Home Assistant config-flow link starts setup of an integration **already installed**; it cannot download arbitrary custom component code from GitLab. Do not invent a GitLab HACS URL or claim a setup badge installs packages.

- **Recommended for convenient install/update:** use GitLab for all development and CI; after owner approval, publish a sanitized GitHub distribution mirror (or a release-only GitHub repository) with the same HACS-compatible layout and matching version/tag. HACS can install it as a custom integration repository; no HACS default-store submission is necessary for this stage. The GitHub copy is only a distribution endpoint; GitLab remains authoritative. Never create, push to, or make a mirror public without the owner's explicit approval and an approved GitHub owner/repository name. Never mirror private history, credentials, the personal default hood MAC, proprietary decompiled code, or private logs.
- **GitLab-only alternative:** implement a versioned downloadable GitLab release ZIP and manual install/update workflow (or owner-approved deployment instructions using Git); provide the setup badge after installation. No GitHub account or HACS is required for this route, but the badge alone cannot install the code. Private releases may require GitLab authentication; do not embed tokens in links.

### B02-P-A — Package preparation (both routes)

1. Inspect the actual repository and move the integration package, if required, to `custom_components/berbel/` (one integration directory). Use Git moves, preserve package contents and domain `berbel`; adjust test import paths and README test/install commands to match the new layout. This task explicitly permits this packaging migration; do not change unrelated source.
2. Update the manifest for HACS requirements: valid version, documentation and issue tracker pointing to the actual GitLab repo, owner-approved codeowners, preserve bluetooth dependency and config flow. Check official integration and HACS requirements before editing. Include root `hacs.json` with the integration name and any genuinely established minimum HA version; no unverified version constraints. Example minimal file:

   ```json
   {
     "name": "Berbel 2018 BLE"
   }
   ```

   Use only original or authorized brand assets if needed for current HACS validation; do not copy proprietary artwork. Keep README, tests and docs outside the runtime directory. Ensure generic/blank MAC input rather than the owner's address in any distributable package, without breaking an existing config entry.
3. Add a minimal GitLab CI pipeline that runs the regression suite and builds a release ZIP containing `custom_components/berbel/manifest.json` and all integration runtime files (including translations). Validate the ZIP layout and version; exclude docs, tests, caches, personal data and build secrets from the runtime package. Provide the actual GitLab release/download link once repository details and release assets are available; do not fabricate one. Owner approves publication/tag. Keep a working release ZIP for manual rollback.
4. Update README with separate **Installation** (download via GitLab or HACS, as chosen), **Add to Home Assistant** (configuration after installation and restart), **Update** and **Troubleshooting** sections. Document native local USB Bluetooth requirement and existing effect/fan functions; do not advertise unimplemented functionality. Explain migration from the manually copied folder: preserve config entry, remove/replace only component code, restart Core, do not delete the HA device or entities. Back up the current folder before updating.
5. Add this exact setup badge using the existing domain:

   ```markdown
   [![Add Berbel to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=berbel)
   ```

   Label it as setup **after installing and restarting**. This link cannot download code. For a household already using the integration, a second config entry is unnecessary.

### B02-P-B — Optional HACS distribution (only after owner selects mirror route)

- Prepare the approved GitHub distribution repository, with the sanitized source and matching versions. If GitLab mirroring is requested, choose a supported workflow without exposing credentials; owner configures restricted authentication/secret storage privately. Do not automate publication until explicitly authorized.
- Add a second README badge for HACS installation after the owner provides real GitHub coordinates. Replace the placeholders below before committing a final public link:

   ```markdown
   [![Install Berbel via HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=GITHUB_OWNER&repository=GITHUB_REPO&category=integration)
   ```

   With HACS installed, this opens the repository in HACS; the user confirms the download, restarts HA when required, then uses the setup badge or the integration UI. Do not promise a silent one-click installation.
- Test HACS repository recognition, a fresh download, and a subsequent version update in a controlled HA environment or with the owner supervising. Record the actual versions tested.

### Acceptance criteria

- Existing tests pass following the directory migration, ZIP contains exactly the expected runtime tree, and manifest version matches the release. No changes to the established GATT handshake or hardware commands.
- README includes working, correctly labeled setup and installation instructions; links reference real releases/repositories, or clearly identify pending publication. No credentials in docs or CI scripts. A GitLab-only path works without HACS.
- Existing HAOS config and entity IDs survive a code update; owner verifies fan and effect light still work. Fresh installation and setup badge are tested by owner. For HACS route, repo button opens real repository and HACS installs/updates the component; no new entry is created when updating.
- No external repository, publication, release tag, or host deployment by the agent without explicit approval. If the owner selects GitLab-only, mark HACS installation as deferred rather than claiming that HACS works against GitLab directly.

References: https://www.hacs.xyz/docs/publish/integration/ ; https://www.hacs.xyz/docs/publish/start/ ; https://my.home-assistant.io/create-link/.

**Prompt for the local agent after B02 is accepted:**

> Implement only B02-P-A from ROADMAP.md on a new packaging branch. Preserve existing behavior and IDs. Prepare the HACS-ready directory and metadata, GitLab release ZIP/CI, and README installation/update/setup instructions with the correct My Home Assistant configuration badge. Explain the GitLab-only route and ask before implementing/publishing the GitHub HACS mirror. Run tests and validate the ZIP. Stop before deploying, pushing or tagging anything. Do not start B03.

## B03 — Other lights

Add cooktop (`09`, TX bit 3) and ceiling/ambience (`0d`, TX bit 19). The user's three lights are cooktop, normal/effect and ceiling/ambience; confirm labels and actual fixture behavior. Use existing common toggle helper and per-light confirmed state, not independent BLE clients or duplicated lock. Keep stable effect unique ID. Use known CF capability bits to avoid claiming optional light functionality when unsupported; ask about device-specific flags if inconsistent. Cooktop has no explicit existence bit in supplied CF. Expose on/off only initially.

**Acceptance:** one write at most per affected light; redundant on/off no-op; each independent TX bit changes; no state corruption across entities; failures safe and no repeats; owner verifies physical toggles separately from HA and the remote. Do not expose brightness yet.

## B04 — Dimming (evidence first)

Source provides start/stop for cooktop, effect, ceiling (0f/10, 11/12, 25/26). This does **not** establish absolute brightness or a known direction. First collect supervised app behavior/trace and determine whether brightness feedback exists, direction/limits, ramp speed and stop/disconnect semantics. Investigate unknown characteristics read-only/notifications only under explicit owner approval; never assume meaning or write to them.

Then choose a design:
- If absolute measured/settable levels are proven, implement HA brightness with actual state feedback and tests for endpoints/direction.
- If only a relative start/stop operation is available and safe, consider explicit bounded dimming actions rather than an absolute slider. Provide serialized start/stop, a finite deadline, stop on cancellation/failure where possible, and document limitations. No restart-resume or queued start commands.
- If reliable stop cannot be proven, defer the controls.

**Acceptance:** reliable stop is verified; commands cannot leave a lamp ramping unintentionally; fail-safe behavior and realistic feedback documented and tested. No fabricated brightness.

## B05 — Lift (evidence and human supervision first)

Up/down source bytes 0a/0b; TX movement field bits 7–8; no verified stop/position/limits. Determine whether each command moves once, latches, or toggles and whether the physical remote/app has a separate stop action. The owner must supervise all movements, with path unobstructed and physical remote available. Never move at startup/reconnect/unload or in background tests. No automatic retries.

Only after evidence: possibly expose a cover entity with only supported movement features, or explicit directional actions if a cover would misrepresent behavior. Never implement percentage position, stop button or open/closed state without corresponding confirmed semantics. If a safe movement interface cannot be established, leave lift unsupported.

**Acceptance:** physical direction and cancellation/end behavior proven; actual notifications reflect movement; concurrent commands cannot conflict; no autonomous moves; clear limitations; owner signs off.

## B06 — Additional features

First add read-only filter saturation diagnostics/binary sensors using TX bits 4 and 11. Owner verifies semantics with app or actual indicated state. Then optionally after-run and recirculation, separately and only when control semantics are established; do not conflate active trailing with power off. Maintenance resets, factory reset, configuration curve/lift changes and auto learning are explicitly excluded unless specifically requested and verified. Add capabilities only when evidence supports them.

## B07 — Release readiness

- Preserve working installation config and unique IDs; remove personal default MAC before publishing; clean translations and public documentation.
- Test restart/reconnect/unload, remote/app coexistence, and HA API compatibility against the intended Core release(s). Document confirmed model(s) and unsupported hardware/proxies.
- Maintain the B02-P package layout, release ZIP, README links and GitLab CI. If the owner has selected GitHub distribution, verify HACS install/update and consider optional default-store submission now; do not require HACS for GitLab manual deployment.
- Expand the existing GitLab CI with HA-specific validation only if approved. Explicitly protect main and review changes via merge requests.
- Owner approves release/version/tag, license and whether the repo is public. Do not include private traces, MAC addresses, proprietary Android source or secrets in releases.

## Fan task prompt (only if B02-A is not yet complete)

> Read AGENTS.md, PROTOCOL.md and ROADMAP.md. Implement **only B02-A** on the current feature branch. First inspect the relevant code and tests and outline the minimal changes, mapping policy and uncertainty around off (00) and level 5. Wait for my approval. After approval, implement native fan power and ordinary speed control using the existing shared connection and notification-confirmed command lock. Keep the successful local GATT handshake and existing effect light unchanged. Add regression tests and run the full suite. Do not connect to real hardware, deploy, push, tag or merge. Report changed files, test results and B02-B manual verification steps. Stop before any other task.
