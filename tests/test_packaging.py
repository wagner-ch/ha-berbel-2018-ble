"""Offline checks for the HACS repository structure and installation metadata."""

from pathlib import Path
import json
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "custom_components" / "berbel_2018_ble"
REPOSITORY = "https://github.com/wagner-ch/ha-berbel-2018-ble"


class PackagingTests(unittest.TestCase):
    def test_integration_layout(self):
        packages = {path.name for path in PACKAGE.parent.iterdir() if path.is_dir() and not path.name.startswith(".")}
        self.assertEqual(packages, {"berbel_2018_ble"})
        self.assertFalse((ROOT / "berbel_2018_ble").exists())
        for name in ("__init__.py", "config_flow.py", "connection.py", "const.py",
                     "gatt.py", "protocol.py", "fan.py", "light.py", "button.py", "diagnostics.py",
                     "dimming_probe.py", "brightness.py", "services.py", "services.yaml", "binary_sensor.py",
                     "strings.json", "translations/en.json", "manifest.json", "brand/icon.png"):
            with self.subTest(name=name):
                self.assertTrue((PACKAGE / name).is_file())

    def test_hacs_and_integration_metadata(self):
        hacs = json.loads((ROOT / "hacs.json").read_text())
        manifest = json.loads((PACKAGE / "manifest.json").read_text())
        self.assertEqual(hacs["name"], manifest["name"])
        self.assertFalse(hacs.get("content_in_root", False))
        self.assertFalse(hacs.get("zip_release", False))
        self.assertIs(hacs.get("hide_default_branch"), True)
        self.assertEqual(manifest["domain"], PACKAGE.name)
        self.assertRegex(manifest["version"], r"^(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:b[1-9][0-9]*)?$")
        self.assertEqual(manifest["documentation"], REPOSITORY + "#readme")
        self.assertEqual(manifest["issue_tracker"], REPOSITORY + "/issues")
        self.assertTrue(manifest["codeowners"])
        self.assertTrue(manifest["config_flow"])

    def test_license_in_repository_and_installation(self):
        license_text = (ROOT / "LICENSE").read_bytes()
        self.assertIn(b"MIT License", license_text)
        self.assertEqual((PACKAGE / "LICENSE").read_bytes(), license_text)
        self.assertTrue((ROOT / "THIRD_PARTY_NOTICES.md").is_file())
        self.assertIn("[MIT License](LICENSE)", (ROOT / "README.md").read_text())

    def test_dimming_diagnostic_action_metadata(self):
        action = "capture_dimming_diagnostics"
        self.assertIn(action + ":", (PACKAGE / "services.yaml").read_text())
        for path in ("strings.json", "translations/en.json"):
            metadata = json.loads((PACKAGE / path).read_text())["services"][action]
            self.assertTrue(metadata["name"])
            self.assertIn("60 seconds", metadata["description"])

    def test_supervised_dimming_action_metadata(self):
        action = "test_dimming_pulse"
        self.assertIn(action + ":", (PACKAGE / "services.yaml").read_text())
        for path in ("strings.json", "translations/en.json"):
            metadata = json.loads((PACKAGE / path).read_text())["services"][action]
            self.assertTrue(metadata["name"])
            self.assertEqual(set(metadata["fields"]), {"light", "seconds", "supervised"})
            self.assertIn("never automate", metadata["description"].lower())

    def test_relative_dim_action_retained_without_button_metadata(self):
        self.assertIn("dim_light:", (PACKAGE / "services.yaml").read_text())
        for path in ("strings.json", "translations/en.json"):
            metadata = json.loads((PACKAGE / path).read_text())
            self.assertEqual(set(metadata["services"]["dim_light"]["fields"]), {"light", "seconds"})
            for channel in ("cooktop", "effect", "ceiling"):
                self.assertNotIn("dim_" + channel, metadata["entity"]["button"])
        self.assertIn("Platform.BUTTON", (PACKAGE / "__init__.py").read_text())

    def test_supervised_lift_action_metadata(self):
        self.assertIn("test_lift_command:", (PACKAGE / "services.yaml").read_text())
        for path in ("strings.json", "translations/en.json"):
            metadata = json.loads((PACKAGE / path).read_text())["services"]["test_lift_command"]
            self.assertEqual(set(metadata["fields"]), {"command", "supervised"})
            self.assertIn("never automate", metadata["description"].lower())
            self.assertIn("not actual motion", metadata["description"].lower())

    def test_lift_button_metadata(self):
        for path in ("strings.json", "translations/en.json"):
            metadata = json.loads((PACKAGE / path).read_text())["entity"]["button"]
            for command in ("up", "down", "stop"):
                self.assertEqual(metadata["lift_" + command]["name"], "Lift " + command)

    def test_post_run_entity_metadata(self):
        for path in ("strings.json", "translations/en.json"):
            metadata = json.loads((PACKAGE / path).read_text())["entity"]
            self.assertEqual(metadata["button"]["start_post_run"]["name"], "Start post-run")
            self.assertEqual(metadata["binary_sensor"]["post_run_active"]["name"], "Post-run active")
        self.assertIn("Platform.BINARY_SENSOR", (PACKAGE / "__init__.py").read_text())

    def test_brightness_calibration_metadata(self):
        for path in ("strings.json", "translations/en.json"):
            metadata = json.loads((PACKAGE / path).read_text())
            self.assertEqual(set(metadata["options"]["step"]["init"]["data"]),
                             {"cooktop_sweep_seconds", "effect_sweep_seconds", "ceiling_sweep_seconds"})
        self.assertIn("OptionsFlowWithReload", (PACKAGE / "config_flow.py").read_text())

    def test_english_translation_matches_strings(self):
        strings = json.loads((PACKAGE / "strings.json").read_text())
        english = json.loads((PACKAGE / "translations/en.json").read_text())
        self.assertEqual(strings, english)
        self.assertNotIn("beta use only", english["services"]["dim_light"]["description"])
        self.assertIn("supervising", english["services"]["dim_light"]["description"])

    def test_icon_and_readme_links(self):
        png = (PACKAGE / "brand/icon.png").read_bytes()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), (256, 256))
        readme = (ROOT / "README.md").read_text()
        self.assertIn("redirect/hacs_repository/?owner=wagner-ch&repository=ha-berbel-2018-ble&category=integration", readme)
        self.assertIn("redirect/config_flow_start/?domain=berbel_2018_ble", readme)
        self.assertIn("/config/custom_components/berbel_2018_ble/manifest.json", readme)


if __name__ == "__main__":
    unittest.main()
