import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import panel
from scripts import build_demo, build_release


class DistributionTest(unittest.TestCase):
    def test_pages_is_reproducible_and_isolated(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / "sessions").mkdir()
            (home / "sessions" / "private-file.jsonl").write_text(
                json.dumps(
                    {"type": "session_meta", "payload": {"id": "private-canary"}}
                )
            )
            with patch.object(panel, "HOME", home), patch.object(panel, "cache", {}):
                javascript = build_demo.javascript()
                self.assertEqual(panel.cache, {})
        self.assertNotIn("private-canary", javascript)
        self.assertEqual(build_demo.OUTPUT.read_text(encoding="utf8"), javascript)

    def test_sample_accounts_for_each_source(self):
        data = build_demo.demo()
        self.assertTrue(data["demo"])
        self.assertTrue(all(key.startswith("demo-") for key in data["threads"]))
        self.assertTrue(all(t[2].startswith("Demo/") for t in data["threads"].values()))
        stats = data["stats"]
        for key in [
            "record_sum",
            "counter_sum",
            "compact_sum",
            "verified_turns",
            "legacy_ok",
        ]:
            self.assertGreater(stats[key], 0)
        self.assertEqual(sum(row[7] for row in data["rows"]), stats["total"])
        self.assertEqual(
            stats["total"], stats["verified_tokens"] + stats["legacy_verified_tokens"]
        )

    def test_snapshot_and_live_have_no_demo_script(self):
        for data in [
            None,
            {"threads": {"x": ["</script>", "sample", "sample", "chat"]}},
        ]:
            html = panel.page(data).decode()
            self.assertNotIn(panel.DEMO_SCRIPT, html)
            self.assertNotIn("<script src=", html)
            start = html.split("<script>const initialReport = ", 1)[1]
            self.assertEqual(json.loads(start.split(";</script>", 1)[0]), data)

    def test_missing_data_marker_stops_packaging(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "broken.html"
            for n in (0, 2):
                p.write_text(panel.DEMO_SCRIPT * n)
                with patch.object(panel, "TEMPLATE", p), self.assertRaises(ValueError):
                    panel.page(None)

    def test_windows_resource_matches_ui(self):
        version = build_release.VERSION
        info = (build_release.ROOT / "version_info.txt").read_text(encoding="utf8")
        self.assertIn(f'"ProductVersion", "{version}"', info)
        self.assertIn(f'"FileVersion", "{version}.0"', info)
        self.assertIn(
            f'<span class="version">{version}</span>',
            panel.TEMPLATE.read_text(encoding="utf8"),
        )

    def test_zip_allowlist_and_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder)
            (dist / build_release.EXE).write_bytes(b"sample")
            (dist / "private.csv").write_text("do not ship")
            with patch.object(build_release, "DIST", dist):
                build_release.package()
            package = dist / build_release.PACKAGE
            with zipfile.ZipFile(package) as z:
                self.assertEqual(
                    z.namelist(), [build_release.EXE, "LICENSE", *build_release.NOTICES]
                )
            expected = hashlib.sha256(package.read_bytes()).hexdigest()
            self.assertEqual(
                (dist / "SHA256SUMS.txt").read_text(), f"{expected}  {package.name}\n"
            )
