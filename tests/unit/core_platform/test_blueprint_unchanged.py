"""The Blueprint stays the Owner's own text (Project Owner 2026-12-20, docs/business/kesesuaian_blueprint.md).

Any change to docs/AIOS_ARCHITECTURE_v1.md fails this test; differences from the Blueprint are recorded in
kesesuaian_blueprint.md instead. Only an explicit Owner decision may update the fingerprint below."""

import hashlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BLUEPRINT = ROOT / "docs" / "AIOS_ARCHITECTURE_v1.md"
FINGERPRINT = "a101e04fd8dd36a8c8bb6c4ce3f9e5bd7013956738386b2eac8748a4398e7dab"


class BlueprintUnchangedTests(unittest.TestCase):
    def test_the_blueprint_is_the_owners_original_text(self):
        self.assertEqual(hashlib.sha256(BLUEPRINT.read_bytes()).hexdigest(), FINGERPRINT,
                         "Blueprint changed: record differences in docs/business/kesesuaian_blueprint.md instead")

    def test_the_comparison_names_the_blueprint(self):
        comparison = (ROOT / "docs" / "business" / "kesesuaian_blueprint.md").read_text(encoding="utf-8")
        self.assertIn("docs/AIOS_ARCHITECTURE_v1.md", comparison)


if __name__ == "__main__":
    unittest.main()
