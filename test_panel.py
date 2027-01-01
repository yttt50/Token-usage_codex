import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import zstandard

import panel


def usage(n, cached=0, output=0, reasoning=0):
    return {
        "input_tokens": n,
        "cached_input_tokens": cached,
        "output_tokens": output,
        "reasoning_output_tokens": reasoning,
        "total_tokens": n + output,
    }


def event(total, last):
    return {
        "type": "event_msg",
        "timestamp": "2026-01-01T16:30:00Z",
        "payload": {
            "type": "token_count",
            "info": {"total_token_usage": total, "last_token_usage": last},
        },
    }


class DashboardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(panel, "HOME", self.root))
        self.enterContext(patch.object(panel, "cache", {}))

    def log(self, sid, events, parent=None, compressed=False):
        records = [
            {
                "type": "session_meta",
                "payload": {"id": sid, "cwd": "sample", "forked_from_id": parent},
            },
            {"type": "turn_context", "payload": {"model": "gpt-6.3-astra"}},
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


def record(rid, step, total=None, turn_end=None, **fields):
    return {
        "type": "token_usage_record",
        "timestamp": "2026-01-01T16:30:00Z",
        "payload": {
            "response_id": rid,
            "usage": step,
            "turn_id": "turn",
            "turn_token_usage": turn_end or total or step,
            "thread_token_usage": total or step,
            **fields,
        },
    }


class ReconciliationTests(unittest.TestCase):
    setUp = DashboardTest.setUp
    log = DashboardTest.log

    def check(self, expected, **stats):
        report = panel.report()
        self.assertEqual(report["stats"]["total"], expected)
        self.assertEqual(sum(r[7] for r in report["rows"]), expected)
        for r in report["rows"]:
            self.assertLessEqual(r[4], r[3])
            self.assertLessEqual(r[6], r[5])
            self.assertLessEqual(r[3] + r[5], r[7])
        for k, v in stats.items():
            self.assertEqual(report["stats"][k], v, k)
        return report

    def test_same_amount_different_ids_and_independent_counters(self):
        step = usage(100, 80, 10, 3)
        for sid in ("s1", "s2"):
            self.log(sid, [record("id-" + sid, step), event(step, step)])
        for sid in ("s3", "s4"):
            self.log(sid, [event(step, step)])
        self.check(440, mirrors=2, verified_turns=2, counter_count=2)

    def test_compaction_is_a_response_and_its_copy_is_not(self):
        a, b, c = usage(10), usage(60), usage(5)
        comp = record("compress", b, usage(70))
        self.log(
            "a",
            [
                record("first", a),
                event(a, a),
                comp,
                {
                    "type": "compacted",
                    "timestamp": comp["timestamp"],
                    "payload": {
                        "compaction_response_id": "compress",
                        "latest_token_usage_record": comp["payload"],
                    },
                },
                event(a, {"total_tokens": 3}),
                record("next", c, usage(75)),
                event(usage(15), c),
            ],
        )
        self.check(75, compact_sum=60, record_sum=15, counter_sum=0, verified_turns=1)

    def test_compaction_only_copy_and_trailing_response(self):
        r = record("c", usage(400))
        self.log(
            "a",
            [
                {
                    "type": "compacted",
                    "timestamp": r["timestamp"],
                    "payload": {
                        "compaction_response_id": "c",
                        "latest_token_usage_record": r["payload"],
                    },
                },
                record("after", usage(25), usage(425)),
            ],
        )
        self.check(425, compact_sum=400, record_sum=25)

    def test_same_response_id_and_duplicate_archives(self):
        r = record("r", usage(5))
        self.log("a", [r, r, event(usage(5), usage(5))])
        self.log("a", [r, event(usage(5), usage(5))], compressed=True)
        self.check(5, repeat_id=2, verified_turns=1)

    def test_unrelated_response_id_collision_is_reported(self):
        self.log("a", [record("one", usage(5)), record("one", usage(20))])
        self.check(5, conflicts=1)

    def test_branch_sorts_first_and_child_total_skips_a_parent_step(self):
        self.log(
            "z",
            [event(usage(10), usage(10)), event(usage(25), usage(15))],
            compressed=True,
        )
        self.log(
            "a", [event(usage(10), usage(10)), event(usage(45), usage(20))], parent="z"
        )
        self.check(45, gaps=0, replay=1, inherited=1)

    def test_modern_fork_no_baseline_or_foreign_replay(self):
        self.log("p", [record("p1", usage(100), thread_id="p")])
        self.log(
            "a",
            [
                record("p1", usage(100), thread_id="p"),
                record("child", usage(8), usage(108), usage(8), thread_id="a"),
                event(usage(90), usage(8)),
            ],
            parent="p",
        )
        self.check(108, verified_turns=2, foreign=1)

    def test_legacy_seed_is_context_not_generated_usage(self):
        self.log(
            "a",
            [
                {"type": "compacted", "payload": {}},
                event(usage(3000), {"total_tokens": 123}),
                event(usage(3011), usage(11)),
            ],
        )
        self.check(11, seeds=1, base_tokens=3000)

    def test_counter_reset(self):
        self.log(
            "a",
            [
                event(usage(30), usage(30)),
                event(usage(5), usage(5)),
                event(usage(12), usage(7)),
            ],
        )
        self.check(42, resets=1)

    def test_conservative_gap(self):
        self.log("a", [event(usage(20), usage(20)), event(usage(120), usage(30))])
        data = self.check(120, gaps=1, gap_sum=70)
        self.assertEqual(sum(r[9] for r in data["rows"]), 70)

    def test_new_and_old_format_mixed_without_mirror(self):
        self.log(
            "a",
            [
                event(usage(20), usage(20)),
                record("m", usage(30), usage(50), usage(30)),
                event(usage(70), usage(20)),
            ],
        )
        self.check(70, gaps=0, verified_turns=1)

    def test_mirror_before_record(self):
        self.log("s", [event(usage(12), usage(12)), record("r", usage(12))])
        self.check(12, mirrors=1)

    def test_partial_variants_and_last_only(self):
        self.log(
            "a", [event(usage(20), None), event(usage(55), None), event(None, usage(3))]
        )
        self.check(58, delta_only=2, last_only=1)

    def test_missing_parent_and_no_known_initial_step(self):
        self.log(
            "c", [event(usage(4000), None), event(usage(4020), None)], parent="unknown"
        )
        self.check(20, missing_parent=1, unknown_base=1)

    def test_bad_components_and_rollup_do_not_override_records(self):
        self.log("a", [record("bad", usage(10, 15), turn_end=usage(7))])
        d = self.check(10, mismatch_turns=1, invalid_parts=1)
        self.assertEqual(d["rows"][0][3:7], [0] * 4)
        self.assertEqual(d["rows"][0][9], 10)

    def test_response_takes_precedence_across_beijing_midnight(self):
        step = usage(7)
        r = record("r", step, model="a-different-model")
        r["timestamp"] = "2026-01-01T15:59:59.999Z"
        self.log("s", [r, event(step, step)])
        d = self.check(7)
        self.assertEqual(d["rows"][0][0], "2026-01-01T23")
        self.assertEqual(d["rows"][0][2], "a-different-model")
        self.assertEqual(d["rows"][0][9], 7)

    def test_zstd_multiframe_and_truncation(self):
        self.log("s", [event(usage(10), usage(10))], compressed=True)
        f = self.root / "archived_sessions/s.jsonl.zst"
        payload = json.dumps(event(usage(28), usage(18))).encode() + b"\n"
        blob = f.read_bytes() + zstandard.ZstdCompressor().compress(payload)
        f.write_bytes(blob)
        self.check(28, compressed=1)
        f.write_bytes(blob[:-2])
        self.check(0, failed=1)
        f.write_bytes(blob)
        self.check(28, failed=0)

    def test_incomplete_tail_recovers_and_field_order_is_irrelevant(self):
        self.log("s", [event(usage(4), usage(4))])
        f = self.root / "sessions/s.jsonl"
        blob = f.read_bytes()
        payload = json.dumps(
            {"padding": "x" * 4096, **event(usage(11), usage(7))}
        ).encode()
        f.write_bytes(blob + payload[:-4])
        self.check(4, errors=1)
        f.write_bytes(blob + payload)
        self.check(11, errors=0)
        f.unlink()
        self.check(0, files=0)

    def test_sqlite_cross_check_never_adds_index_to_sum(self):
        import sqlite3

        db = sqlite3.connect(self.root / "state_7.sqlite")
        with db:
            db.execute("create table threads(id text,tokens_used int)")
            db.executemany(
                "insert into threads values(?,?)", [("a", 40), ("b", 45), ("c", 99999)]
            )
        db.close()
        self.log("a", [event(usage(40), usage(40))])
        self.log("b", [event(usage(1), usage(1))])
        self.check(41, legacy_ok=1, legacy_mismatch=1, missing=1)

    def test_randomized_stream_with_identical_usage_and_duplicate_events(self):
        import random

        rng = random.Random(34)
        total = 0
        for i in range(10):
            events = []
            end = 0
            for j in range(30):
                step = rng.randint(1, 10)
                end += step
                r = record(f"{i}-{j}", usage(step), usage(end))
                events.append(r)
                if rng.random() < 0.5:
                    events.append(r)
                if rng.random() < 0.8:
                    events.extend([event(usage(end), usage(step))] * rng.randint(1, 3))
            self.log(str(i), events, compressed=bool(i % 2))
            total += end
        self.check(total, verified_turns=10, counter_sum=0)


if __name__ == "__main__":
    unittest.main()
