"""Release workflow policy tests; no GitHub credentials or network needed."""

import unittest
from scripts.release_version import validate_release


class ReleaseVersionTests(unittest.TestCase):
    def test_beta_tag_on_review_branch_and_main(self):
        for ref in ("refs/heads/feature/lights", "refs/heads/main"):
            with self.subTest(ref=ref):
                self.assertEqual(validate_release("0.4.0b1", "beta", ref, False), "v0.4.0b1")

    def test_stable_requires_acceptance_and_main(self):
        self.assertEqual(validate_release("0.4.0", "stable", "refs/heads/main", True), "v0.4.0")
        for ref, accepted in (("refs/heads/main", False), ("refs/heads/feature/lights", True)):
            with self.subTest(ref=ref, accepted=accepted), self.assertRaises(ValueError):
                validate_release("0.4.0", "stable", ref, accepted)

    def test_channel_must_match_manifest(self):
        for version, channel in (("0.4.0", "beta"), ("0.4.0b2", "stable")):
            with self.subTest(version=version, channel=channel), self.assertRaises(ValueError):
                validate_release(version, channel, "refs/heads/main", True)

    def test_invalid_version_rejected(self):
        for version in ("v0.4.0", "0.4", "0.4.0-beta.1", "0.4.0b0", "00.4.0",
                        "0.4.0b01", "0.4.0\n", "0.4.0;echo bad", None):
            with self.subTest(version=version), self.assertRaises(ValueError):
                validate_release(version, "stable", "refs/heads/main", True)

    def test_release_requires_branch_and_known_channel(self):
        for channel, ref in (("stable", "refs/tags/v0.4.0"), ("beta", "refs/tags/v0.4.0b1"),
                             ("nightly", "refs/heads/main")):
            with self.subTest(channel=channel, ref=ref), self.assertRaises(ValueError):
                validate_release("0.4.0", channel, ref, True)


if __name__ == "__main__":
    unittest.main()
