from __future__ import annotations

import sys
import unittest
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - provides a clear result on unsupported Python
    tomllib = None


ROOT = Path(__file__).resolve().parents[1]


class ProfileTests(unittest.TestCase):
    @unittest.skipIf(tomllib is None, "Python 3.11+ is required to parse profile TOML")
    def test_each_route_profile_matches_the_frozen_matrix(self) -> None:
        expected = {
            "madv2_think_astra_max": ("gpt-6.3-astra", "max", "read-only"),
            "madv2_execute_i0_astra_low": ("gpt-6.3-astra", "low", "workspace-write"),
            "madv2_execute_i1_astra_high": ("gpt-6.3-astra", "high", "workspace-write"),
            "madv2_execute_i2_astra_xhigh": ("gpt-6.3-astra", "xhigh", "workspace-write"),
            "madv2_execute_i3_astra_max": ("gpt-6.3-astra", "max", "workspace-write"),
            "madv2_audit_a0_astra_high": ("gpt-6.3-astra", "high", "read-only"),
            "madv2_audit_a1_astra_xhigh": ("gpt-6.3-astra", "xhigh", "read-only"),
            "madv2_audit_a2_astra_max": ("gpt-6.3-astra", "max", "read-only"),
        }
        profile_files = list((ROOT / "profiles").glob("*.toml"))
        self.assertEqual(len(profile_files), len(expected))
        for path in profile_files:
            with self.subTest(profile=path.name):
                profile = tomllib.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(profile["name"], path.stem)
                self.assertEqual(
                    (profile["model"], profile["model_reasoning_effort"], profile["sandbox_mode"]),
                    expected[path.stem],
                )
                self.assertTrue(profile["description"].strip())
                self.assertTrue(profile["developer_instructions"].strip())


if __name__ == "__main__":
    unittest.main()
