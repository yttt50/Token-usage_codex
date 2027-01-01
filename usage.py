"""Read local rollouts without retaining messages, then reconcile usage streams."""

import datetime as dt
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import zstandard as z

TZ = dt.timezone(dt.timedelta(hours=8))
KEYS = (
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
    "total_tokens",
)


class Usage(NamedTuple):
    input: int
    cached: int
    output: int
    reasoning: int
    total: int

    def minus(self, other):
        return Usage(*(x - y for x, y in zip(self, other)))

    def valid(self):
        return (
            min(self) >= 0
            and self.input + self.output == self.total
            and self.cached <= self.input
            and self.reasoning <= self.output
        )


ZERO = Usage(0, 0, 0, 0, 0)


def counts(obj):
    if not obj:
        return None
    if not isinstance(obj, dict):
        raise TypeError("invalid usage")
    vals = [obj.get(key, 0) for key in KEYS]
    if any(type(n) is not int or n < 0 for n in vals):
        raise ValueError("invalid token count")
    if "total_tokens" not in obj:
        vals[4] = vals[0] + vals[2]
    return Usage(*vals)


@dataclass(slots=True)
class Event:
    stamp: str
    model: str
    turn: str
    total: Usage | None
    last: Usage | None
    # A response record and its following token_count are separate signals.
    record: bool = False
    rid: str = ""
    owner: str = ""
    compact: bool = False
    seed: bool = False
    turn_total: Usage | None = None


@dataclass
class Log:
    sid: str
    parent: str = ""
    cwd: str = ""
    source: str = ""
    events: list[Event] = field(default_factory=list)
    compact_ids: set = field(default_factory=set)
    issues: Counter = field(default_factory=Counter)


def zstd_lines(fp):
    """Check the final frame too. A stream reader can silently accept truncation."""
    decoder = None
    pending = bytearray()
    while chunk := fp.read(65536):
        while chunk:
            if decoder is None:
                decoder = z.ZstdDecompressor().decompressobj()
            block = decoder.decompress(chunk)
            chunk = decoder.unused_data
            if decoder.eof:
                decoder = None
            if not block:
                continue
            parts = block.split(b"\n")
            pending.extend(parts[0])
            if len(parts) > 1:
                yield pending
                yield from parts[1:-1]
                pending = bytearray(parts[-1])
    if decoder is not None:
        raise z.ZstdError("partial zstd frame")
    if pending:
        yield bytes(pending)


def stamp(s):
    t = dt.datetime.fromisoformat(s)
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.UTC)
    return t.astimezone(TZ).isoformat(timespec="microseconds")[:26]


def text(value):
    return value if isinstance(value, str) else ""


# Skip bulky tool and message bodies only when the *outer* type is unambiguous.
SKIP = re.compile(
    rb'^\s*\{\s*(?:"timestamp"\s*:\s*"[^"]+"\s*,\s*)?(?:"ordinal"\s*:\s*\d+\s*,\s*)?"type"\s*:\s*"(?:response_item|world_state|item_completed)"'
)
SKIP_MSG = re.compile(
    rb'^\s*\{\s*"timestamp"\s*:\s*"[^"]+"\s*,\s*(?:"ordinal"\s*:\s*\d+\s*,\s*)?"type"\s*:\s*"event_msg"\s*,\s*"payload"\s*:\s*\{\s*"type"\s*:\s*"(?:item_completed|agent_message|user_message|agent_reasoning|exec_command_end)"'
)


def parse(path: Path) -> Log:
    log = Log(path.name.split(".jsonl")[0][-36:])
    got_meta = False
    model = turn = ""
    after_compaction = False
    with path.open("rb") as fp:
        lines = zstd_lines(fp) if path.suffix == ".zst" else fp
        for line in lines:
            head = line[:300]
            if not head.strip() and not line.strip():
                continue
            if SKIP.match(head) or SKIP_MSG.match(head):
                continue
            try:
                j = json.loads(line)
                kind = j["type"]
                v = j.get("payload") or {}
                if kind == "event_msg" and v.get("type") == "token_usage_record":
                    kind = "token_usage_record"
                if kind == "session_meta" and not got_meta:
                    got_meta = True
                    log.sid = text(v.get("id")) or log.sid
                    log.cwd = text(v.get("cwd"))
                    log.source = text(v.get("thread_source"))
                    base = v.get("history_base") or {}
                    log.parent = text(v.get("forked_from_id")) or text(
                        base.get("thread_id")
                    )
                elif kind == "turn_context":
                    model = text(v.get("model")) or model
                    turn = text(v.get("turn_id")) or turn
                elif kind == "event_msg" and v.get("type") in (
                    "task_started",
                    "turn_started",
                ):
                    turn = text(v.get("turn_id"))
                    after_compaction = False
                elif kind in ("compacted", "token_usage_record"):
                    nested = kind == "compacted"
                    if nested:
                        after_compaction = True
                        comp_id = text(v.get("compaction_response_id"))
                        if comp_id:
                            log.compact_ids.add(comp_id)
                        v = v.get("latest_token_usage_record") or {}
                        if not comp_id or v.get("response_id") != comp_id:
                            continue
                        # Normally a copy of the preceding direct record.
                        if log.events and log.events[-1].rid == comp_id:
                            continue
                    u = counts(v.get("usage"))
                    if not u or not u.total:
                        log.issues["errors"] += 1
                        continue
                    log.events.append(
                        Event(
                            stamp(j["timestamp"]),
                            text(v.get("model")) or model,
                            text(v.get("turn_id")) or turn,
                            counts(v.get("thread_token_usage")),
                            u,
                            True,
                            text(v.get("response_id")),
                            text(v.get("thread_id")),
                            nested,
                            turn_total=counts(v.get("turn_token_usage")),
                        )
                    )
                elif (
                    kind == "event_msg"
                    and v.get("type") == "token_count"
                    and v.get("info")
                ):
                    info = v["info"]
                    total = counts(info.get("total_token_usage"))
                    last = counts(info.get("last_token_usage"))
                    if not total and not last:
                        log.issues["errors"] += 1
                        continue
                    log.events.append(
                        Event(
                            stamp(j["timestamp"]),
                            model,
                            turn,
                            total,
                            last,
                            seed=after_compaction,
                        )
                    )
                    after_compaction = False
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                OverflowError,
                RecursionError,
            ):
                log.issues["errors"] += 1
    return log


def scan(home, cache, stats):
    """Merge segments by thread, never by session_id shared with spawned agents."""
    files = sorted(
        (
            f
            for d in ("sessions", "archived_sessions")
            for f in (home / d).rglob("*.jsonl*")
            if f.name.endswith((".jsonl", ".jsonl.zst"))
        ),
        key=lambda f: f.name,
    )
    for deleted in cache.keys() - set(files):
        del cache[deleted]
    merged = {}
    for f in files:
        try:
            st = f.stat()
            key = (st.st_size, st.st_mtime_ns)
            if f not in cache or cache[f][0] != key:
                part = parse(f)
                after = f.stat()
                if (after.st_size, after.st_mtime_ns) != key:
                    stats["changing"] += 1
                    cache.pop(f, None)
                else:
                    cache[f] = key, part
            else:
                part = cache[f][1]
        except (OSError, z.ZstdError):
            stats["failed"] += 1
            continue
        stats["files"] += 1
        stats["compressed"] += int(f.suffix == ".zst")
        stats.update(part.issues)
        log = merged.setdefault(part.sid, Log(part.sid))
        log.parent = log.parent or part.parent
        log.cwd = log.cwd or part.cwd
        log.source = log.source or part.source
        log.events.extend(part.events)
        log.compact_ids.update(part.compact_ids)
    for log in merged.values():
        log.events.sort(key=lambda e: e.stamp)
    return merged


@dataclass(slots=True)
class Entry:
    sid: str
    event: Event
    usage: Usage
    method: str


def reconcile(logs, stats, alerts):
    """Attribute one usage event once. Never add a thread/turn total to records."""
    totals = {
        sid: {e.total for e in log.events if not e.record and e.total}
        for sid, log in logs.items()
    }
    seen_ids = {}
    for sid, log in logs.items():
        inherited = totals.get(log.parent, set()) if log.parent != sid else set()
        if log.parent and log.parent not in logs:
            alerts[sid].append("父会话缺失")
            stats["missing_parent"] += 1
        prefix = bool(log.parent)
        previous = None
        previous_stamp = ""
        pending = []
        turns = defaultdict(list)
        # Some providers send the counter before the corresponding record.
        mirrors = {(e.total, e.last) for e in log.events if e.record and e.total}
        seen_counters = set()
        local_records = set()
        for e in log.events:
            t, a = e.total, e.last
            if e.record:
                if e.owner and e.owner != sid:
                    stats["foreign"] += 1
                    continue
                if e.rid:
                    if e.rid in seen_ids:
                        stats["repeat_id"] += 1
                        if seen_ids[e.rid] != a:
                            stats["conflicts"] += 1
                        continue
                    seen_ids[e.rid] = a
                else:
                    key = (e.stamp, e.turn, t, a)
                    if key in local_records:
                        stats["repeat_event"] += 1
                        continue
                    local_records.add(key)
                    stats["no_id"] += 1
                if e.turn:
                    turns[e.turn].append(e)
                else:
                    stats["no_turn"] += 1
                compact = e.compact or e.rid in log.compact_ids
                pending.append(e)
                if not a.valid():
                    stats["invalid_parts"] += 1
                    a = Usage(0, 0, 0, 0, a.total)
                yield Entry(sid, e, a, "compact" if compact else "record")
                continue

            # Same cumulative counters can be posted again for a rate-limit
            # refresh, compaction, resume or an archived copy of the same log.
            key = (e.stamp, t, a)
            if (t is not None and t == previous) or key in seen_counters:
                if pending and pending[-1].last == a:
                    pending.clear()
                stats["repeat_event"] += 1
                continue
            seen_counters.add(key)
            old, old_stamp = previous, previous_stamp
            previous, previous_stamp = t, e.stamp
            if prefix and t and t in inherited:
                stats["replay"] += 1
                continue
            prefix = False
            diff = t.minus(old or ZERO) if t else None
            # The cumulative stream often EXCLUDES compaction responses and
            # can have a different starting value from thread_token_usage.
            # Match actual step values, not equality of the two running totals.
            paired = (t, a) in mirrors or any(
                (
                    a is not None
                    and (r.last == a or (not a.valid() and r.last.total == a.total))
                    and not (
                        old
                        and diff
                        and diff.total > a.total
                        and r.total != t
                        and not r.compact
                        and r.rid not in log.compact_ids
                        and diff.minus(a).valid()
                        and diff.minus(a).total >= a.total
                    )
                )
                or (r.total is not None and r.total == t)
                or (not a and diff and r.last.total == diff.total)
                for r in pending
            )
            if not paired and not a and pending and diff:
                paired = sum(r.last.total for r in pending) == diff.total
            # A direct usage record may have no mirror, e.g. during updates.
            # Never include it a second time in a later cumulative gap.
            unpaired = [
                r for r in pending if not (r.compact or r.rid in log.compact_ids)
            ]
            pending.clear()
            if paired:
                stats["mirrors"] += 1
                continue
            # A first post-compaction placeholder reports context size, not
            # a transaction. Never charge the preceding inherited snapshot.
            if (
                e.seed
                and a
                and not a.input
                and not a.output
                and (not old or not diff or diff.total <= 0)
            ):
                alerts[sid].append(f"起始基数 {(t.total if t else 0):,} 未计")
                stats["seeds"] += 1
                stats["base_tokens"] += t.total if t else 0
                continue
            if unpaired and old and diff and diff.total > 0:
                covered = Usage(*(sum(col) for col in zip(*(r.last for r in unpaired))))
                remainder = diff.minus(covered)
                if remainder.valid() and (not a or remainder.total >= a.total):
                    diff = remainder
                    if not diff.total:
                        stats["mirrors"] += 1
                        continue
            if not t and a:
                stats["last_only"] += 1
            if diff and diff.total < 0:
                stats["resets"] += 1
            if diff and diff.total == 0:
                stats["conflicts"] += 1
                continue
            if a and a.total and diff and diff.total == a.total and diff.valid():
                u = diff
                if a.valid() and a != diff:
                    stats["conflicts"] += 1
                    u = a
            elif a and a.total:
                u = a
                if diff and diff.total > a.total:
                    base = t.minus(a)
                    if base in inherited:
                        stats["inherited"] += 1
                    elif old and diff.minus(a).valid():
                        # Two observed endpoints. The intervening amount is
                        # known but not its request count or exact event time.
                        extra = diff.minus(a)
                        alerts[sid].append(f"累计补差 {extra.total:,}")
                        stats["gaps"] += 1
                        stats["gap_tokens"] += extra.total
                        if old_stamp[:10] != e.stamp[:10]:
                            stats["gap_dates"] += 1
                        yield Entry(sid, e, extra, "gap")
                    elif not old:
                        alerts[sid].append(f"起始基数 {diff.total - a.total:,} 未计")
                        stats["unknown_base"] += 1
                        stats["base_tokens"] += diff.total - a.total
                    else:
                        stats["conflicts"] += 1
                elif diff and 0 < diff.total < a.total:
                    stats["conflicts"] += 1
            elif diff and diff.total > 0 and (old or not log.parent):
                u = diff
                stats["delta_only"] += 1
            elif diff and diff.total > 0 and log.parent:
                alerts[sid].append(f"起始基数 {diff.total:,} 未计")
                stats["unknown_base"] += 1
                stats["base_tokens"] += diff.total
                continue
            else:
                stats["errors"] += 1
                continue
            if u.total <= 0:
                continue
            if not u.valid():
                u = Usage(0, 0, 0, 0, u.total)
                stats["partial"] += 1
            yield Entry(sid, e, u, "counter")

        # Independent terminal tally for each turn, even if a session rolled back.
        for events in turns.values():
            end = events[-1].turn_total
            if end is None:
                stats["unchecked_turns"] += 1
                continue
            observed = Usage(*(sum(col) for col in zip(*(e.last for e in events))))
            if observed == end:
                stats["verified_turns"] += 1
                stats["verified_tokens"] += end.total
            else:
                alerts[sid].append(
                    f"轮次不一致（逐条 {observed.total:,}，轮末 {end.total:,}）"
                )
                stats["mismatch_turns"] += 1
                stats["mismatch_abs"] += abs(end.total - observed.total)
    stats["duplicates"] = sum(
        stats[k] for k in ("replay", "repeat_event", "repeat_id", "foreign")
    )
