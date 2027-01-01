import datetime as dt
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

from usage import TZ, reconcile, scan

HOME = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
TEMPLATE = Path(__file__).with_name("docs") / "index.html"
DEMO_SCRIPT = '<script src="./demo.js"></script>'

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


def index(home):
    paths = sorted(home.glob("state_*.sqlite"), key=lambda p: p.name, reverse=True)
    for path in paths:
        try:
            db = sqlite3.connect(
                path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.3
            )
            try:
                columns = {row[1] for row in db.execute("pragma table_info(threads)")}
                if "id" not in columns:
                    continue
                fields = ["id", "name", "model", "thread_source", "tokens_used"]
                query = (
                    "select "
                    + ",".join(k if k in columns else "NULL" for k in fields)
                    + " from threads"
                )
                return {
                    i: (n or "", m or "", s or "", total)
                    for i, n, m, s, total in db.execute(query)
                }
            finally:
                db.close()
        except (OSError, sqlite3.Error):
            continue
    return {}


def check_legacy(logs, info, by_session, alerts, stats):
    """Audit using SQLite endpoints. Index values are never added to usage."""
    for sid, log in logs.items():
        if not log.events or any(e.record for e in log.events):
            continue
        stored = info.get(sid, (None,) * 4)[3]
        if stored is None:
            stats["legacy_unchecked"] += 1
            continue
        parent = logs.get(log.parent)
        parent_set = (
            {e.total for e in parent.events if e.total and not e.record}
            if parent
            else set()
        )
        base = 0
        for e in log.events:
            if not e.total:
                break
            if e.total in parent_set:
                base = e.total.total
                continue
            if e.seed and e.last and not e.last.input and not e.last.output:
                base = e.total.total
            elif e.last and (not base or e.total.minus(e.last) in parent_set):
                base = max(base, e.total.total - e.last.total)
            break
        if stored - base == by_session[sid]:
            stats["legacy_ok"] += 1
            stats["legacy_verified_tokens"] += by_session[sid]
        else:
            stats["legacy_mismatch"] += 1
            alerts[sid].append(["index", stored - base, by_session[sid]])


def report(*, home=None):
    """Use a separate cache for a caller-supplied log directory."""
    root = HOME if home is None else home
    info = index(root)
    stats = Counter()
    logs = scan(root, cache if home is None else {}, stats)
    threads = {}
    alerts = defaultdict(list)
    by_session = Counter()
    groups = defaultdict(lambda: [0] * 8)
    roles = {
        "subagent",
        "guardian_review",
        "agent_created_thread",
        "agent_forked_thread",
    }
    for sid, log in logs.items():
        name, _, source, _ = info.get(sid, ("", "", "", None))
        role = source or log.source
        path = log.cwd.removeprefix(chr(92) * 2 + "?" + chr(92)) or "未知目录"
        project = Path(path).name or path
        threads[sid] = [name[:90], project, path, role if role in roles else "chat"]

    for row in reconcile(logs, stats, alerts):
        e, sid, method = row.event, row.sid, row.method
        inp, c, out, r, total = row.usage
        model = e.model or info.get(sid, ("", "", ""))[1] or "未知模型"
        if not e.model:
            stats["fallback"] += 1
        if method == "gap":
            model = "未分配模型"
        rate = prices.get(model) if row.usage.valid() and method != "gap" else None
        long = inp > 272000 and model != "gpt-5.4-mini"
        cost = 0
        if rate:
            x, y, w = rate
            cost = ((inp - c) * x + c * y) * (2 if long else 1) + out * w * (
                1.5 if long else 1
            )
        stats[method + "_count"] += 1
        stats[method + "_sum"] += total
        stats["total"] += total
        by_session[sid] += total
        g = groups[e.stamp[:13], sid, model, method, e.turn if method != "gap" else ""]
        for i, val in enumerate(
            (
                inp,
                c,
                out,
                r,
                total,
                cost / 1e6,
                total if not rate else 0,
                int(method != "gap"),
            )
        ):
            g[i] += val
    check_legacy(logs, info, by_session, alerts, stats)
    stats["total"] += 0
    stats["missing"] = len(set(info) - set(threads))
    stats["sessions"] = len(threads)
    stats["noindex"] = int(not info)
    return {
        "now": dt.datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "stats": stats,
        "threads": threads,
        "alerts": dict(alerts),
        "prices": prices,
        "rows": [
            [h, sid, m, *vals, method, turn]
            for (h, sid, m, method, turn), vals in sorted(groups.items())
        ],
    }


def page(data):
    """Desktop and snapshot pages are self-contained and never load demo.js."""
    html = TEMPLATE.read_text(encoding="utf-8-sig")
    if html.count(DEMO_SCRIPT) != 1:
        raise ValueError("Missing or duplicate dashboard data source")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    return html.replace(
        DEMO_SCRIPT, f"<script>const initialReport = {payload};</script>"
    ).encode()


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
                    body = page(None)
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
            except Exception:  # noqa: BLE001 - do not return local exception details to clients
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
