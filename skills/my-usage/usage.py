"""Lifetime Claude Code token totals from the transcripts on this computer.

Keeps a tally in <config>/lifetime-usage/usage.db (message id, time, model and
token counts only), so totals survive Claude Code deleting old transcripts.
Only new transcript data is read on each run. Nothing leaves the computer.
"""
import json
import os
import re
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor

CONFIG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
WIDTH = 20  # longest bar, in characters
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
TAIL = 64  # bytes kept to detect a file that was rewritten instead of appended to


def scan(job):
    path, offset, tail = job
    found, bad = {}, 0
    try:
        with open(path, "rb") as f:
            if offset:
                f.seek(offset - len(tail))
                if f.read(len(tail)) != tail:
                    offset = 0
            f.seek(offset)
            for line in f:
                complete = line.endswith(b"\n")
                if b'"usage"' in line:
                    try:
                        add(found, json.loads(line))
                    except ValueError:
                        bad += complete
                if complete:
                    offset += len(line)
            start = max(0, offset - TAIL)
            f.seek(start)
            tail = f.read(offset - start)
    except OSError:
        return path, None, None, found, bad
    return path, offset, tail, found, bad


def add(found, entry):
    if not isinstance(entry, dict) or entry.get("type") != "assistant":
        return
    msg = entry.get("message")
    if not isinstance(msg, dict):
        return
    use, mid, model = msg.get("usage"), msg.get("id"), msg.get("model") or "unknown"
    if not isinstance(use, dict) or not mid or model == "<synthetic>":
        return
    counts = [use.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens",
                                        "cache_read_input_tokens", "output_tokens")]
    ts = entry.get("timestamp") or ""
    old = found.get(mid)
    if old:  # one message is logged several times while it streams
        counts = [max(a, b) for a, b in zip(old[2:], counts)]
        ts = min(t for t in (old[0], ts) if t) if (old[0] or ts) else ""
        model = old[1]
    found[mid] = [ts, model, *counts]


def main():
    os.makedirs(os.path.join(CONFIG, "lifetime-usage"), exist_ok=True)
    db = sqlite3.connect(os.path.join(CONFIG, "lifetime-usage", "usage.db"), timeout=30)
    db.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, offset INT, tail BLOB)")
    db.execute("CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY, ts TEXT, model TEXT,"
               " input INT, cache_write INT, cache_read INT, output INT)")
    known = {p: (o, t) for p, o, t in db.execute("SELECT path, offset, tail FROM files")}

    jobs, pending = [], 0
    for folder, _, names in os.walk(os.path.join(CONFIG, "projects")):
        for name in names:
            if name.endswith(".jsonl"):
                path = os.path.join(folder, name)
                try:
                    size = os.path.getsize(path)
                except OSError:
                    continue
                offset, tail = known.get(path, (0, b""))
                if size != offset:
                    jobs.append((size - offset, (path, offset, tail)))
                    pending += abs(size - offset)
    jobs = [j for _, j in sorted(jobs, key=lambda x: -x[0])]

    if pending > 50_000_000:
        with ProcessPoolExecutor(min(4, max(1, (os.cpu_count() or 2) // 2))) as pool:
            results = list(pool.map(scan, jobs))
    else:
        results = [scan(j) for j in jobs]

    unread = bad = 0
    with db:
        for path, offset, tail, found, broken in results:
            bad += broken
            db.executemany(
                "INSERT INTO messages VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET"
                " ts=CASE WHEN ts='' OR (excluded.ts<>'' AND excluded.ts<ts) THEN excluded.ts ELSE ts END,"
                " input=max(input,excluded.input), cache_write=max(cache_write,excluded.cache_write),"
                " cache_read=max(cache_read,excluded.cache_read), output=max(output,excluded.output)",
                [(mid, *row) for mid, row in found.items()])
            if offset is None:
                unread += 1
            else:
                db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?)", (path, offset, tail))
    report(db, unread, bad)


def short(n, units, digits):
    for size, unit in zip((1e9, 1e6, 1e3), units):
        if n >= size * 0.9995:
            return f"{n / size:.{digits}f}{unit}"
    return str(n)


def model_name(model):
    """claude-opus-5-6-20261001 -> Opus 5.6; anything unfamiliar is shown as it is."""
    m = re.fullmatch(r"claude-(?:(\d+)-(?:(\d)-)?)?([a-z]+)(?:-(\d{1,2}))?(?:-(\d{1,2}))?(?:[-@]\d{8})?(?:\[1m\])?", model)
    if not m:
        return model
    version = ".".join(x for x in (m[1], m[2], m[4], m[5]) if x)
    return f"{m[3].capitalize()} {version}".strip()


def bars(title, rows):
    top, wide = max(v for _, v in rows) or 1, max(len(k) for k, _ in rows)
    lines = [title]
    for label, value in rows:
        size = value / top * WIDTH
        bar = "█" * round(size) if size >= 0.5 else "▏" if value else ""
        lines.append(f"  {label:<{wide}}  {bar:<{WIDTH}}  {short(value, 'BMK', 1):>6}")
    return "\n".join(lines)


def report(db, unread, bad):
    n, i, w, r, o, first = db.execute(
        "SELECT count(*), sum(input), sum(cache_write), sum(cache_read), sum(output),"
        " date(min(nullif(ts,'')),'localtime') FROM messages").fetchone()
    if not n:
        print("No Claude Code usage found on this computer.")
        return
    total = i + w + r + o
    months, models = [], {}
    for key, value in db.execute("SELECT strftime('%Y-%m', nullif(ts,''), 'localtime'),"
                                 " sum(input+cache_write+cache_read+output) FROM messages GROUP BY 1 ORDER BY 1"):
        months.append((f"{MONTHS[int(key[5:]) - 1]} {key[:4]}" if key else "No date", value))
    for key, value in db.execute("SELECT model, sum(input+cache_write+cache_read+output) FROM messages GROUP BY 1"):
        models[model_name(key)] = models.get(model_name(key), 0) + value
    models = sorted(models.items(), key=lambda x: -x[1])
    if len(months) > 12:
        months = [("Earlier", sum(v for _, v in months[:-12]))] + months[-12:]
    if len(models) > 8:
        models = models[:7] + [("Other", sum(v for _, v in models[7:]))]

    since = f" since {MONTHS[int(first[5:7]) - 1]} {int(first[8:])}, {first[:4]}" if first else ""
    print(f"# {short(total, (' billion', ' million', ' thousand'), 2)} tokens\n")
    print(f"{total:,} in total{since}, across {n:,} Claude messages.\n")
    print("```")
    print("\n\n".join((bars("BY MONTH", months), bars("BY MODEL", models),
                       bars("BY TYPE", [("Re-read from cache", r), ("Saved to cache", w),
                                        ("Written by Claude", o), ("New input", i)]))))
    print("```\n")
    print("Claude Code on this computer only. claude.ai chats, cloud sessions and other computers are not counted.")
    if unread or bad:
        print(f"Note: {unread} files could not be opened and {bad} lines could not be read.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows may default to one without bars
    main()
