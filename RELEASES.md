# Release channels and maintainer workflow

HACS provides the Home Assistant update entity and optional prerelease switch. There is only one repository, one integration domain and one installed copy. Git branches are for development; the published GitHub **release**, not just a commit or tag, determines the available update. See [HACS publishing versions](https://www.hacs.dev/docs/publish/start/#versions) and [prerelease switch](https://www.hacs.dev/docs/use/entities/switch/).

| Channel | Manifest version | GitHub tag | GitHub release flag |
|---|---|---|---|
| Beta | `0.4.0b1`, `0.4.0b2`, ... | `v0.4.0b1`, `v0.4.0b2`, ... | Prerelease; never Latest |
| Stable | `0.4.0` | `v0.4.0` | Non-prerelease; Latest |

Examples show the version format, not a scheduled release. Keep version progression monotonic within each channel. Stable users get stable releases only; testers can opt in to newer prereleases and later receive the final stable version. Do not install the default branch: it may contain merged but untested code. From the B07 candidate HACS metadata hides the default-branch option; use published stable or opt-in beta releases.

## Existing releases and release-ready candidates

The owner confirmed v0.3.0 as fully functional and stable on the tested hood. It remains a valid stable rollback release; do not reclassify it.

The existing v0.4.0b1 prerelease tag already points to the main commit with manifest version 0.3.0. Do not move or overwrite it. v0.4.0b2 was used for the opt-in diagnostics on `feature/b04-dimming-feedback`; the owner supplied all three captures. The owner accepted the short supervised v0.4.0b3 pulse tests. The owner accepted v0.4.0b4 relative buttons and the 1–8 second action in normal operation. The owner installed v0.4.0b5 and accepted its estimated brightness sliders in normal use. PR #6 promotes the same implementation to v0.4.0. The owner merged PR #6 and published stable v0.4.0. Do not retag or overwrite any beta. Brightness estimates may drift, and a disconnected stop remains unverified; both limitations remain documented.

B05 proceeds on `feature/b05-lift-control` (PR #7), based on stable v0.4.0. v0.5.0b1 was the passive evidence beta; the owner supplied remote observations and TX frames. The owner accepted v0.5.0b2 supervised lift commands in normal use (both directions, stop, reversal, repeated direction no-op, automatic calibrated endpoint stop). The owner tested v0.5.0b3 native lift buttons using that command path, reported that they work perfectly, and requested stable v0.5.0. PR #7 promotes the accepted b3 implementation with documentation and manifest version changes only. The owner merged PR #7 and published stable v0.5.0. Physical motor/position feedback and lost-link stop remain unverified. Do not retag or overwrite the betas.

B06-A proceeds on `feature/b06-post-run`, based on published v0.5.0. v0.6.0b1 includes the manual post-run button and read-only activity sensor. The owner accepted native post-run in v0.6.0b1: HA activation lights the remote's post-run indicator, and the physical remote updates HA status. PR #8 promotes the accepted implementation to v0.6.0 with documentation and manifest version changes only. The owner merged PR #8 and published stable v0.6.0; the GitHub release and ZIP were verified. Do not retag or replace the beta. B07 v1.0.0b1 was published and the owner confirmed the acceptance checklist on 2027-01-02 except idle connection interruption/recovery, explicitly not tested. The owner requested retirement of the three fixed one-second Dim buttons; v1.0.0b2 on the same branch removes only these entities (including exact registry entries), retains nine other entities plus the brightness sliders and duration action, and the owner confirmed the nine entities and dimming controls on 2027-01-02. GitHub CI passed for b2; the owner requested stable v1.0.0, now ready for merge and publication with version and documentation changes only. Idle connection interruption/recovery remains unverified; see [release readiness](RELEASE_READINESS.md). Update any dashboard or automation that refers to a retired button; do not remove or recreate the config entry. Filter and other optional features are deferred.

## Publish future releases

Once the release workflow has been reviewed and merged into main, it is available under **Actions → Publish beta or stable release → Run workflow**. Release publication is never triggered by pushing code, opening a PR or merging it.

1. Prepare a reviewed feature branch with a beta version in `custom_components/berbel_2018_ble/manifest.json`, e.g. `0.4.0b1`. The branch must contain the release workflow. The normal CI tests should pass.
2. Select that branch in the workflow, choose **beta**, and run it only with owner approval. It validates the version, runs all offline tests, checks Python syntax, builds the manual ZIP, then creates a new tag at the tested commit and publishes a GitHub prerelease.
3. Opt into the prerelease channel in HA (see USAGE.md), install the beta and restart Core. Complete the task's hardware acceptance checklist. If needed, fix the feature and publish a new beta version, e.g. `0.4.0b2`. Never replace a previously published tag.
4. After the owner accepts the exact tested feature, prepare the final version (e.g. `0.4.0`) in a review PR; ensure no untested runtime changes have been included. Merge it with owner approval.
5. On main, dispatch the release workflow with **stable** and explicitly check **Owner has completed hardware acceptance**. The workflow rejects non-main stable releases, beta-formatted stable versions and absent acceptance. It runs tests again and publishes a normal GitHub release as Latest.

The workflow uses GitHub's built-in token with contents write permission in the manually triggered publication job; no personal access token or secret is needed. The confirmation checkbox records the maintainer's decision, not an automated hardware test. HACS installs from the tagged source tree (not the optional ZIP). The manifest version and tag must agree apart from the leading `v`. The ZIP is provided for manual installation and rollback.

If the workflow fails before tagging, inspect the logs and fix the error. If it creates the tag but release publication fails, do not overwrite or delete the tag. Verify the existing tag still points to the exact tested commit, then complete the release manually with the appropriate flag and package if the owner approves. A tag alone does not publish an update.

Stable releases and prereleases must always be real published releases, not drafts. Keep the existing component directory, domain and entity identities unchanged. Only the owner may approve release publication and conduct physical tests.
