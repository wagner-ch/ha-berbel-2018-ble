"""Build a manual-install ZIP from the committed integration files (no HA needed)."""

from pathlib import Path
import json
import subprocess
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "custom_components/berbel_2018_ble"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main() -> None:
    manifest_path = f"{PACKAGE}/manifest.json"
    manifest = json.loads(git("show", f"HEAD:{manifest_path}"))
    version = manifest["version"]
    if manifest["domain"] != "berbel_2018_ble":
        raise ValueError("Unexpected integration domain")

    destination = ROOT / "dist" / f"berbel_2018_ble-{version}.zip"
    destination.parent.mkdir(exist_ok=True)
    # Git archive includes only committed files, never local credentials, caches
    # or untracked logs. The ZIP is relative to the HA configuration directory.
    git("archive", "--format=zip", f"--output={destination}", "HEAD", PACKAGE)
    expected = set(git("ls-tree", "-r", "--name-only", "HEAD", PACKAGE).decode().splitlines())
    with ZipFile(destination) as archive:
        actual = {entry.filename for entry in archive.infolist() if not entry.is_dir()}
        if actual != expected or archive.testzip() is not None:
            raise ValueError("Invalid archive or unexpected package files")
        if json.loads(archive.read(manifest_path)) != manifest:
            raise ValueError("Archive manifest does not match committed version")
        if any("__pycache__" in Path(name).parts or name.endswith((".pyc", ".log")) for name in actual):
            raise ValueError("Development files in release archive")
    print(destination.relative_to(ROOT))


if __name__ == "__main__":
    main()
