"""Lifetime Claude Code tokens, and what they cost, from the transcripts on this computer.

Keeps a tally in <config>/lifetime-usage/usage.db (message id, time, model, token
counts and price rate only), so totals survive Claude Code deleting old transcripts.
Only new transcript data is read on each run. Nothing leaves the computer.

Prints a summary and saves the chart as a page next to the tally. With --widget
it prints the chart as HTML instead, for Claude to draw in the conversation.
"""
import json
import os
import pathlib
import re
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date

CONFIG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
# Dollars per million tokens: input, output, cache read. A cache write costs 1.25x the
# input price if it is kept for 5 minutes and 2x if it is kept for an hour.
# https://platform.claude.com/docs/en/about-claude/pricing (December 2026)
PRICES = {
    "Fable 5.2": (8, 40, .2), "Fable 5.1": (10, 50, .25), "Fable 5": (10, 50, 1),
    "Mythos 5.2": (8, 40, .2), "Mythos 5.1": (10, 50, .25), "Mythos 5": (10, 50, 1),
    "Opus 5.6": (4, 20, .2), "Opus 5.5": (4, 20, .2), "Opus 5": (5, 25, .5), "Opus 4.8": (5, 25, .5),
    "Opus 4.7": (5, 25, .5), "Opus 4.6": (5, 25, .5), "Opus 4.5": (5, 25, .5),
    "Opus 4.1": (15, 75, 1.5), "Opus 4": (15, 75, 1.5),
    "Sonnet 5.6": (2, 10, .1), "Sonnet 5.5": (2, 10, .1), "Sonnet 5": (2, 10, .2),
    "Sonnet 4.6": (3, 15, .3), "Sonnet 4.5": (3, 15, .3), "Sonnet 4": (3, 15, .3),
    "Haiku 5.5": (.1, .5, .01), "Haiku 4.5": (1, 5, .1),
}
WIDGET_DATA = 7000  # bytes of daily detail Claude has to copy into the conversation
SCOPE = "Claude Code on this computer only. claude.ai chats, cloud sessions and other computers are not counted."
COST = "Cost is what these tokens would cost at Anthropic's current API prices. On a Claude plan you pay the plan price instead."
# Anthropic's figures for developers at companies, in dollars per day of use: the average,
# and what 90% of users stay under. https://code.claude.com/docs/en/costs (December 2026)
AVERAGE, TOP_10 = 13, 30
TIER = (f"The tier compares your cost per day of use with Anthropic's figures for developers at companies: "
        f"about ${AVERAGE} on average, and under ${TOP_10} for 90% of users.")
PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>my-usage</title>
<style>
:root { color-scheme: light dark; --text-primary: #1a1a1a; --text-secondary: #666; --surface-2: #fff; --bg-neutral: #f4f4f4;
  --border: rgba(11,11,11,.1); --border-strong: rgba(11,11,11,.25); --radius: 8px; --font-voice: Cambria, Georgia, serif; }
@media (prefers-color-scheme: dark) { :root { --text-primary: #efefef; --text-secondary: #9c9c9c; --surface-2: #191919;
  --bg-neutral: #262626; --border: rgba(255,255,255,.1); --border-strong: rgba(255,255,255,.25); } }
body { max-width: 720px; margin: 48px auto; padding: 0 20px; font-family: system-ui, sans-serif;
  background: var(--surface-2); color: var(--text-primary); }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
</style>
"""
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
    kept = use.get("cache_creation")
    counts.append(kept.get("ephemeral_1h_input_tokens") or 0 if isinstance(kept, dict) else -1)  # -1: not recorded
    counts.append((2 if use.get("speed") == "fast" else 1) * (1.1 if use.get("inference_geo") == "us" else 1))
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
               " input INT, cache_write INT, cache_read INT, output INT,"
               " cache_1h INT DEFAULT -1, rate REAL DEFAULT 1)")
    if "cache_1h" not in {c[1] for c in db.execute("PRAGMA table_info(messages)")}:
        with db:  # a tally from before costs were added: read every transcript once more
            db.execute("DELETE FROM files")
            db.execute("ALTER TABLE messages ADD COLUMN cache_1h INT DEFAULT -1")
            db.execute("ALTER TABLE messages ADD COLUMN rate REAL DEFAULT 1")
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
                "INSERT INTO messages VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET"
                " ts=CASE WHEN ts='' OR (excluded.ts<>'' AND excluded.ts<ts) THEN excluded.ts ELSE ts END,"
                " input=max(input,excluded.input), cache_write=max(cache_write,excluded.cache_write),"
                " cache_read=max(cache_read,excluded.cache_read), output=max(output,excluded.output),"
                " cache_1h=max(cache_1h,excluded.cache_1h), rate=max(rate,excluded.rate)",
                [(mid, *row) for mid, row in found.items()])
            if offset is None:
                unread += 1
            else:
                db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?)", (path, offset, tail))
    report(db, unread, bad, "--widget" in sys.argv[1:])


def money(n):
    return f"${n:,.{0 if n >= 100 else 2}f}"


def model_name(model):
    """claude-opus-5-6-20261001 -> Opus 5.6; anything unfamiliar is shown as it is."""
    m = re.fullmatch(r"claude-(?:(\d+)-(?:(\d)-)?)?([a-z]+)(?:-(\d{1,2}))?(?:-(\d{1,2}))?(?:[-@]\d{8})?(?:\[1m\])?", model)
    if not m:
        return model
    version = ".".join(x for x in (m[1], m[2], m[4], m[5]) if x)
    return f"{m[3].capitalize()} {version}".strip()


def priced(db):
    """Rows of (day or None, model, tokens, dollars, written, re-read), and whether part of the cost is estimated."""
    rows = [(d, model_name(m), *rest) for d, m, *rest in db.execute(
        "SELECT date(nullif(ts,''),'localtime'), model,"
        # Haiku 5.5 costs five times as much for prompts over 100,000 tokens
        " rate * CASE WHEN model LIKE '%haiku-5-5%' AND input+cache_write+cache_read > 100000 THEN 5 ELSE 1 END,"
        " sum(input), sum(cache_write), sum(max(cache_1h,0)), sum(CASE WHEN cache_1h<0 THEN cache_write ELSE 0 END),"
        " sum(cache_read), sum(output) FROM messages GROUP BY 1, 2, 3")]
    hour, known = {}, {}
    for _, m, _, _, write, kept, lost, _, _ in rows:
        hour[m] = hour.get(m, 0) + kept
        known[m] = known.get(m, 0) + write - lost
    totals = {}
    for d, m, rate, plain, write, kept, lost, read, out in rows:
        kept += lost * hour[m] / (known[m] or 1)  # not recorded: assume the model's usual mix
        i, o, r = PRICES.get(m, (0, 0, 0))
        cost = rate * (i * (plain + 1.25 * (write - kept) + 2 * kept) + r * read + o * out) / 1e6
        old = totals.get((d, m), (0, 0, 0, 0))
        totals[d, m] = [a + b for a, b in zip(old, (plain + write + read + out, cost, out, read))]
    return [(date.fromisoformat(d) if d else None, m, *t) for (d, m), t in totals.items()], any(x[6] for x in rows)


def tier(rows):
    """Where the average cost of a day of use falls among Claude Code users."""
    days = {x[0] for x in rows if x[0]}
    if len(days) < 7:
        return "Just getting started"
    daily = sum(x[3] for x in rows if x[0]) / len(days)
    if daily > TOP_10:
        return "Top 10% of Claude Code users"
    return "Above average Claude Code user" if daily > AVERAGE else "Steady Claude Code user"


def chart(rows, limit=None):
    """The chart as HTML, and how many months it lists. Tokens are in millions, months are oldest first."""
    def digits(n, k):
        n = float(f"{n:.{k}g}")
        return int(n) if n == int(n) else n

    size, months = {}, {}
    for d, m, *t in rows:
        size[m] = size.get(m, 0) + t[0]
        month = months.setdefault((d.year, d.month) if d else (0, 0), {})
        month.setdefault(m, []).append((d.day if d else 0, *t))
    names = sorted(size, key=size.get, reverse=True)
    data, listed, room = [], 0, limit or float("inf")
    for (y, m), models in sorted(months.items(), reverse=True):
        short, full = {}, {}
        for name, days in models.items():
            tokens, cost, written, reread = (sum(x[k] for x in days) for k in (1, 2, 3, 4))
            first, last = min(days)[0], max(days)[0]
            short[names.index(name)] = [digits(tokens / 1e6, 7), digits(cost, 7), digits(written / 1e6, 5),
                                        digits(reread / 1e6, 7), first]
            by_day = {x[0]: x for x in days}
            full[names.index(name)] = short[names.index(name)] + [
                [digits(by_day[k][j] / scale, 3) if k in by_day else 0 for k in range(first, last + 1)]
                for j, scale in ((1, 1e6), (2, 1))]
        room -= len(json.dumps(full, separators=(",", ":")))
        if y and (room > 0 or not listed):
            listed += 1
            short = full
        data.insert(0, [y, m - 1, short])
    end = max(date.today(), *(x[0] for x in rows if x[0]))
    data = json.dumps({"names": names, "prices": [PRICES.get(n, 0) for n in names], "months": data,
                       "end": [end.year, end.month - 1, end.day]}, separators=(",", ":")).replace("<", "\\u003c")
    html = pathlib.Path(__file__).with_name("chart.html").read_text(encoding="utf-8")
    return html.replace("[[tier]]", tier(rows)).replace("[[data]]", data), listed


def report(db, unread, bad, widget):
    rows, estimated = priced(db)
    if not rows:
        print("No Claude Code usage found on this computer.")
        return
    total, days = sum(x[2] for x in rows), {x[0] for x in rows if x[0]}
    undated = sum(x[2] for x in rows if not x[0])
    unpriced = sorted({x[1] for x in rows} - set(PRICES))
    notes = [SCOPE, COST, TIER]
    if estimated:
        notes.append("Note: part of the cost is an estimate, because some older messages are missing cache details.")
    if unpriced:
        notes.append(f"Note: no listed price for {', '.join(unpriced)}, so the cost leaves it out.")
    if undated:
        notes.append(f"Note: {undated:,} tokens have no date, so they are in the total but not on the chart.")
    if unread or bad:
        notes.append(f"Note: {unread} files could not be opened and {bad} lines could not be read.")
    if widget and days:
        html, listed = chart(rows, WIDGET_DATA)
        if listed < len({(d.year, d.month) for d in days}):
            notes.append(f"The month list shows the latest {listed} months.")
        print("REPLY:", *notes, "WIDGET:", html, sep="\n")
        return
    first = min(days, default=None)
    print(f"# {total:,} tokens\n")
    print(f"**{tier(rows)}**\n")
    print(f"{money(sum(x[3] for x in rows))} at API prices"
          + (f", since {MONTHS[first.month - 1]} {first.day}, {first.year}" if first else "") + ".\n")
    if days:
        page = pathlib.Path(CONFIG, "lifetime-usage", "usage.html").resolve()
        page.write_text(PAGE + chart(rows)[0], encoding="utf-8")
        print(f"[Open your chart]({page.as_uri()})\n")
    print(*notes, sep="\n")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # model names can hold any character
    main()
