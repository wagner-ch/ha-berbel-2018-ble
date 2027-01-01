# Release channels and maintainer workflow

HACS provides the Home Assistant update entity and optional prerelease switch. There is only one repository, one integration domain and one installed copy. Git branches are for development; the published GitHub **release**, not just a commit or tag, determines the available update. See [HACS publishing versions](https://www.hacs.dev/docs/publish/start/#versions) and [prerelease switch](https://www.hacs.dev/docs/use/entities/switch/).

| Channel | Manifest version | GitHub tag | GitHub release flag |
|---|---|---|---|
| Beta | `0.4.0b1`, `0.4.0b2`, ... | `v0.4.0b1`, `v0.4.0b2`, ... | Prerelease; never Latest |
| Stable | `0.4.0` | `v0.4.0` | Non-prerelease; Latest |

Examples show the version format, not a scheduled release. Keep version progression monotonic within each channel. Stable users get stable releases only; testers can opt in to newer prereleases and later receive the final stable version. Do not select the default branch as an installation version for regular users: it may contain merged but untested code.

## Existing v0.3.0 release

v0.3.0 was published as a stable release before hardware acceptance. The owner has reported successful v0.2.1 installation but has not yet tested the v0.3.0 light changes.

One-time correction for the owner: open the [v0.3.0 release](https://github.com/wagner-ch/ha-berbel-2018-ble/releases/tag/v0.3.0), edit it, select **This is a pre-release**, note that physical acceptance is pending, and save. Ensure [v0.2.1](https://github.com/wagner-ch/ha-berbel-2018-ble/releases/tag/v0.2.1) is the Latest stable release. Do not delete, move or recreate either tag. Owners with GitHub CLI access may instead run:

```sh
gh release edit v0.3.0 --repo wagner-ch/ha-berbel-2018-ble --prerelease --latest=false
gh release edit v0.2.1 --repo wagner-ch/ha-berbel-2018-ble --latest
```

This is a historical exception to the beta suffix convention. Beta testers can select the existing v0.3.0 prerelease directly; do not rename the tag. When B03 is accepted, the owner can explicitly reclassify that exact release as stable again if no code changes are needed. Otherwise prepare and test a new higher version. Users already running v0.3.0 who do not want beta code must explicitly redownload v0.2.1 and restart; changing a release flag does not uninstall it.

## Publish future releases

Once the release workflow has been reviewed and merged into main, it is available under **Actions → Publish beta or stable release → Run workflow**. Release publication is never triggered by pushing code, opening a PR or merging it.

1. Prepare a reviewed feature branch with a beta version in `custom_components/berbel_2018_ble/manifest.json`, e.g. `0.4.0b1`. The branch must contain the release workflow. The normal CI tests should pass.
2. Select that branch in the workflow, choose **beta**, and run it only with owner approval. It validates the version, runs all offline tests, checks Python syntax, builds the manual ZIP, then creates a new tag at the tested commit and publishes a GitHub prerelease.
3. Opt into the prerelease channel in HA (see README), install the beta and restart Core. Complete the task's hardware acceptance checklist. If needed, fix the feature and publish a new beta version, e.g. `0.4.0b2`. Never replace a previously published tag.
4. After the owner accepts the exact tested feature, prepare the final version (e.g. `0.4.0`) in a review PR; ensure no untested runtime changes have been included. Merge it with owner approval.
5. On main, dispatch the release workflow with **stable** and explicitly check **Owner has completed hardware acceptance**. The workflow rejects non-main stable releases, beta-formatted stable versions and absent acceptance. It runs tests again and publishes a normal GitHub release as Latest.

The workflow uses GitHub's built-in token with contents write permission in the manually triggered publication job; no personal access token or secret is needed. The confirmation checkbox records the maintainer's decision, not an automated hardware test. HACS installs from the tagged source tree (not the optional ZIP). The manifest version and tag must agree apart from the leading `v`. The ZIP is provided for manual installation and rollback.

If the workflow fails before tagging, inspect the logs and fix the error. If it creates the tag but release publication fails, do not overwrite or delete the tag. Verify the existing tag still points to the exact tested commit, then complete the release manually with the appropriate flag and package if the owner approves. A tag alone does not publish an update.

Stable releases and prereleases must always be real published releases, not drafts. Keep the existing component directory, domain and entity identities unchanged. Only the owner may approve release publication and conduct physical tests.
