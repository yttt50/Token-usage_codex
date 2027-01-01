import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import zstandard

import panel


def usage(n, cached=0, output=0, reasoning=0):
    return dict(
        input_tokens=n,
        cached_input_tokens=cached,
        output_tokens=output,
        reasoning_output_tokens=reasoning,
        total_tokens=n + output,
    )


def event(total, last):
    return dict(
        type="event_msg",
        timestamp="2026-01-01T16:30:00Z",
        payload=dict(
            type="token_count",
            info=dict(total_token_usage=total, last_token_usage=last),
        ),
    )


class DashboardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(panel, "HOME", self.root))
        self.enterContext(patch.object(panel, "cache", {}))

    def log(self, sid, events, parent=None, compressed=False):
        records = [
            dict(
                type="session_meta",
                payload=dict(id=sid, cwd="sample", forked_from_id=parent),
            ),
            dict(type="turn_context", payload=dict(model="gpt-6.3-astra")),
            *events,
        ]
        content = b"".join(json.dumps(r).encode() + b"\n" for r in records)
        folder = self.root / ("archived_sessions" if compressed else "sessions")
        folder.mkdir(exist_ok=True)
        if compressed:
            (folder / (sid + ".jsonl.zst")).write_bytes(
                zstandard.ZstdCompressor().compress(content)
            )
        else:
            (folder / (sid + ".jsonl")).write_bytes(content)

    def test_archived_and_fork(self):
        start = event(usage(100, 50, 20, 5), usage(100, 50, 20, 5))
        self.log("a", [start, start], compressed=True)
        self.log(
            "b", [start, event(usage(110, 55, 22, 6), usage(10, 5, 2, 1))], parent="a"
        )
        data = panel.report()
        self.assertEqual(data["stats"]["duplicates"], 2)
        self.assertEqual(sum(row[7] for row in data["rows"]), 132)
        self.assertEqual(data["rows"][0][0], "2026-01-02T00")
        self.assertAlmostEqual(data["rows"][0][8], (50 * 8 + 50 * 0.4 + 20 * 40) / 1e6)

    def test_inherited_baseline(self):
        self.log("b", [event(usage(50000), usage(200))], parent="a")
        self.assertEqual(panel.report()["rows"][0][7], 200)

    def test_partial_and_refresh(self):
        self.log("a", [event(usage(30000), {"total_tokens": 51})], parent="base")
        row = panel.report()["rows"][0]
        self.assertEqual(row[7:10], [51, 0, 51])
        self.log("a", [event(usage(1), usage(1)), event(usage(3), usage(2))])
        self.assertEqual(panel.report()["rows"][0][7], 3)

    def test_snapshot_escaping(self):
        self.assertNotIn(
            b"</script><script>unsafe", panel.page({"label": "</script><script>unsafe"})
        )


if __name__ == "__main__":
    unittest.main()
