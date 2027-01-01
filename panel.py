import datetime as dt
import io
import json
import os
import secrets
import sqlite3
import sys
import time
import webbrowser
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import zstandard as z

HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
TEMPLATE = Path(__file__).with_name("panel.html")
TZ = dt.timezone(dt.timedelta(hours=8))
prices = {
    "gpt-" + k: v
    for k, v in {
        "6.3-astra": [8, 0.4, 40],
        "6.2-astra": [8, 0.4, 40],
        "6.2-sol": [2, 0.1, 10],
        "6.1-sol": [2, 0.1, 10],
        "6.1-terra": [1, 0.05, 5],
        "6-sol": [2, 0.2, 10],
        "6-astra": [10, 1, 50],
        "6-luna": [0.1, 0.01, 0.5],
        "5.6-sol": [5, 0.5, 30],
        "5.6-terra": [2, 0.2, 12],
        "5.6-luna": [0.2, 0.02, 1.2],
        "5.4-mini": [0.75, 0.075, 4.5],
    }.items()
}
cache = {}
keys = "input_tokens cached_input_tokens output_tokens reasoning_output_tokens total_tokens".split()


def counts(v):
    return tuple(int(v.get(k) or 0) for k in keys)


def parse(f):
    sid = f.name.split(".jsonl")[0][-36:]
    events = []
    errors = 0
    model = ""
    cwd = ""
    parent = ""
    meta = False
    with f.open("rb") as h:
        stream = (
            io.BufferedReader(
                z.ZstdDecompressor().stream_reader(h, read_across_frames=True), 262144
            )
            if f.suffix == ".zst"
            else h
        )
        for line in stream:
            head = line[:155]
            if (
                b"token_count" not in head
                and b"turn_context" not in head
                and b"session_meta" not in head
            ):
                continue
            try:
                j = json.loads(line)
                v = j["payload"]
                if j["type"] == "session_meta" and not meta:
                    sid = v.get("id") or sid
                    cwd = v.get("cwd", "")
                    parent = v.get("forked_from_id")
                    meta = True
                elif j["type"] == "turn_context":
                    model = v.get("model") or model
                elif v.get("type") == "token_count" and v.get("info"):
                    i = v["info"]
                    if not i.get("total_token_usage"):
                        errors += 1
                        continue
                    stamp = (
                        dt.datetime.fromisoformat(j["timestamp"])
                        .astimezone(TZ)
                        .isoformat()[:13]
                    )
                    events.append(
                        (
                            stamp,
                            model,
                            counts(i["total_token_usage"]),
                            counts(i.get("last_token_usage") or {}),
                        )
                    )
            except (ValueError, TypeError, KeyError, AttributeError):
                errors += 1
    return sid, cwd, parent, events, errors


def index():
    paths = sorted(
        HOME.glob("state_*.sqlite"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    for path in paths:
        try:
            db = sqlite3.connect(
                path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.3
            )
            try:
                return {
                    i: (n or "", m or "", s or "")
                    for i, n, m, s in db.execute(
                        "select id,name,model,thread_source from threads"
                    )
                }
            finally:
                db.close()
        except sqlite3.Error:
            continue
    return {}


def report():
    info = index()
    files = sorted(
        [
            f
            for d in ("sessions", "archived_sessions")
            for f in (HOME / d).rglob("*.jsonl*")
            if f.name.endswith((".jsonl", ".jsonl.zst"))
        ],
        key=lambda p: p.name,
    )
    stats = Counter()
    threads = {}
    seen = set()
    prev = {}
    groups = defaultdict(lambda: [0] * 8)
    for f in files:
        try:
            st = f.stat()
            key = (st.st_size, st.st_mtime_ns)
            if f not in cache or cache[f][0] != key:
                cache[f] = (key, parse(f))
            sid, cwd, parent, events, errors = cache[f][1]
        except (OSError, z.ZstdError):
            stats["failed"] += 1
            continue
        stats["errors"] += errors
        stats["files"] += 1
        name, fallback, source = info.get(sid, ("", "", ""))
        role = {"subagent": "子代理", "guardian_review": "自动审核"}.get(source, "对话")
        path = cwd.removeprefix("\\\\?\\")
        project = Path(path).name or path or "未知目录"
        threads[sid] = [name[:90] or role + " · " + sid[:8], project, path, role]
        for stamp, m, t, a in events:
            old = prev.get(sid, (0,) * 5)
            prev[sid] = t
            if t == old or t in seen:
                stats["duplicates"] += 1
                continue
            seen.add(t)
            diff = tuple(x - y for x, y in zip(t, old))
            if diff[-1] == a[-1] and min(diff) >= 0 and diff[0] + diff[2] == diff[-1]:
                u = diff
            elif a[-1] > 0 and a[0] + a[2] == a[-1]:
                u = a
                if diff[-1] != a[-1]:
                    stats["jumps"] += 1
            elif a[-1] > 0:
                u = (0, 0, 0, 0, a[-1])
                stats["partial"] += 1
            elif (
                not parent
                and diff[-1] > 0
                and min(diff) >= 0
                and diff[0] + diff[2] == diff[-1]
            ):
                u = diff
            else:
                stats["errors"] += 1
                continue
            inp, c, out, r, total = u
            if total <= 0:
                continue
            model = m or fallback or "未知模型"
            if not m:
                stats["fallback"] += 1
            rate = prices.get(model) if inp + out == total else None
            long = inp > 272000 and model != "gpt-5.4-mini"
            cost = 0
            if rate:
                x, y, w = rate
                cost = ((inp - c) * x + c * y) * (2 if long else 1) + out * w * (
                    1.5 if long else 1
                )
            vals = [inp, c, out, r, total, cost / 1e6, total if not rate else 0, 1]
            g = groups[stamp, sid, model]
            for i, val in enumerate(vals):
                g[i] += val
    stats["missing"] = len(set(info) - set(threads))
    stats["sessions"] = len(threads)
    stats["noindex"] = int(not info)
    return dict(
        now=dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        stats=stats,
        threads=threads,
        prices=prices,
        rows=[[k[0], k[1], k[2], *v] for k, v in sorted(groups.items())],
    )


def page(data):
    return (
        TEMPLATE.read_text(encoding="utf-8-sig")
        .replace(
            "__DATA__",
            json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
                "<", r"\u003c"
            ),
        )
        .encode()
    )


def serve():
    prefix = "/" + secrets.token_urlsafe(20) + "/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != host or self.path not in (
                prefix,
                prefix + "data",
                prefix + "ping",
            ):
                self.send_error(404)
                return
            server.last = time.monotonic()
            try:
                if self.path == prefix:
                    body = TEMPLATE.read_bytes().replace(b"__DATA__", b"null")
                    mime = "text/html"
                elif self.path.endswith("ping"):
                    body = b"{}"
                    mime = "application/json"
                else:
                    body = json.dumps(report(), ensure_ascii=False).encode()
                    mime = "application/json"
                self.send_response(200)
                self.send_header("Content-Type", mime + "; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except OSError:
                pass
            except Exception:
                self.send_error(500)

    class Server(HTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(2)
            return sock, addr

    with Server(("127.0.0.1", 0), Handler) as server:
        host = "127.0.0.1:" + str(server.server_port)
        server.last = time.monotonic()
        server.timeout = 2
        webbrowser.open("http://" + host + prefix)
        while time.monotonic() - server.last < 150:
            server.handle_request()


if __name__ == "__main__":
    if "--snapshot" in sys.argv:
        data = report()
        Path(sys.argv[sys.argv.index("--snapshot") + 1]).write_bytes(page(data))
    else:
        serve()
