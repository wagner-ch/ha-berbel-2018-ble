"""Validate the version and release channel before publishing any GitHub tag."""

import argparse
import json
from pathlib import Path
import re

MANIFEST = Path(__file__).resolve().parents[1] / "custom_components/berbel_2018_ble/manifest.json"
VERSION_PATTERN = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(b[1-9]\d*)?", re.ASCII)


def validate_release(version: str, channel: str, ref: str, hardware_accepted: bool) -> str:
    """Return a canonical GitHub tag, or reject an unsafe release request."""
    if not isinstance(version, str) or not (match := VERSION_PATTERN.fullmatch(version)):
        raise ValueError("Use X.Y.Z for stable releases or X.Y.ZbN (N >= 1) for beta releases")
    if not ref.startswith("refs/heads/"):
        raise ValueError("Select a branch, not a tag, to publish a release")
    if channel == "beta":
        if not match.group(4):
            raise ValueError("Beta releases require a beta manifest version (e.g. 0.4.0b1)")
    elif channel == "stable":
        if match.group(4):
            raise ValueError("Stable releases require a final manifest version (e.g. 0.4.0)")
        if ref != "refs/heads/main":
            raise ValueError("Stable releases may only be published from main")
        if hardware_accepted is not True:
            raise ValueError("Stable releases require explicit owner hardware acceptance")
    else:
        raise ValueError("Unknown release channel")
    return f"v{version}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=["beta", "stable"], required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--hardware-accepted", choices=["true", "false"], default="false")
    args = parser.parse_args()
    version = json.loads(MANIFEST.read_text())["version"]
    try:
        tag = validate_release(version, args.channel, args.ref, args.hardware_accepted == "true")
    except ValueError as exc:
        parser.error(str(exc))
    print(tag)


if __name__ == "__main__":
    main()
