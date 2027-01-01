"""Build the static Pages dataset from fictional, isolated Codex rollouts."""

import argparse
import datetime as dt
import json
import random
import sqlite3
import tempfile
from itertools import accumulate
from pathlib import Path

import zstandard

import panel
from usage import KEYS

OUTPUT = panel.TEMPLATE.with_name("demo.js")
NOW = dt.datetime(2026, 12, 26, 21, 30, tzinfo=panel.TZ)
PROJECTS = {
    "Atlas": ["Map search", "Offline routes", "Pin labels", "Map tiles"],
    "Soundbox": ["Track queue", "Album covers", "Audio controls"],
    "Pixel Garden": ["Sprite editor", "Weather effects", "Cloud layers"],
    "Daybook": ["Markdown preview", "Weekly summary"],
    "Orbit CLI": ["Import command", "Shell completion"],
}
MODELS = ("gpt-6.3-astra", "gpt-6.2-sol", "gpt-5.4-mini")


def step(rng):
    inputs, outputs = rng.randint(10000, 182000), rng.randint(400, 12000)
    values = (
        inputs,
        rng.randint(inputs // 3, inputs),
        outputs,
        rng.randint(0, outputs),
        inputs + outputs,
    )
    return dict(zip(KEYS, values))


def create_sample(root):
    rng = random.Random(120)
    labels = [
        (project, title) for project, titles in PROJECTS.items() for title in titles
    ]
    samples = [[] for _ in labels]
    for offset in range(185, -1, -1):
        day = NOW - dt.timedelta(days=offset)
        if offset > 30 and rng.randrange(4) == 0:
            continue
        volume = rng.randint(2, 6 if day.weekday() > 4 else 12)
        for hour in sorted(rng.sample(range(8, 22), volume)):
            i = rng.randrange(len(labels))
            samples[i].append((day.replace(hour=hour).isoformat(), step(rng)))

    index = []
    for i, ((project, title), events) in enumerate(zip(labels, samples)):
        sid = f"demo-{i:02d}"
        model = MODELS[i % len(MODELS)]
        role = ("chat", "subagent", "chat", "guardian_review")[i % 4]
        header = {"id": sid, "cwd": f"Demo/{project}", "thread_source": role}
        lines = [{"type": "session_meta", "payload": header}]
        lines.append({"type": "turn_context", "payload": {"model": model}})
        totals = accumulate(
            (usage for _, usage in events), lambda a, b: {k: a[k] + b[k] for k in KEYS}
        )
        legacy = i == len(labels) - 1
        for j, ((time, usage), total) in enumerate(zip(events, totals)):
            rid = f"{sid}-{j:03d}"
            if legacy:
                kind = "event_msg"
                payload = {
                    "type": "token_count",
                    "info": {"last_token_usage": usage, "total_token_usage": total},
                }
            else:
                kind = "token_usage_record"
                payload = {
                    "turn_id": rid,
                    "response_id": rid,
                    "model": model,
                    "usage": usage,
                    "turn_token_usage": usage,
                    "thread_token_usage": total,
                }
            lines.append({"type": kind, "timestamp": time, "payload": payload})
            if not legacy and j % 17 == 5:
                lines.append(
                    {
                        "type": "compacted",
                        "timestamp": time,
                        "payload": {
                            "compaction_response_id": rid,
                            "latest_token_usage_record": payload,
                        },
                    }
                )
        index.append((sid, title, total["total_tokens"]))
        data = b"".join(json.dumps(line).encode() + b"\n" for line in lines)
        if legacy:
            (root / "archived_sessions" / (sid + ".jsonl.zst")).write_bytes(
                zstandard.ZstdCompressor().compress(data)
            )
        else:
            (root / "sessions" / (sid + ".jsonl")).write_bytes(data)

    db = sqlite3.connect(root / "state_1.sqlite")
    try:
        with db:
            db.execute("create table threads(id text, name text, tokens_used int)")
            db.executemany("insert into threads values(?,?,?)", index)
    finally:
        db.close()
    return sum(row[2] for row in index)


def demo():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "sessions").mkdir()
        (root / "archived_sessions").mkdir()
        expected = create_sample(root)
        data = panel.report(home=root)
    if data["stats"]["total"] != expected or data["alerts"]:
        raise ValueError("Demo counters do not reconcile")
    data.update(demo=True, now=NOW.strftime("%Y-%m-%d %H:%M:%S"))
    return data


def javascript():
    content = json.dumps(
        demo(), ensure_ascii=True, sort_keys=True, separators=(",", ":")
    )
    return (
        "// Synthetic data. Rebuild with python -m scripts.build_demo\nconst initialReport = "
        + content
        + ";\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    generated = javascript()
    if args.check:
        if OUTPUT.read_text(encoding="utf-8") != generated:
            raise SystemExit("Demo data differs. Run python -m scripts.build_demo")
    else:
        OUTPUT.write_text(generated, encoding="utf-8", newline="\n")
