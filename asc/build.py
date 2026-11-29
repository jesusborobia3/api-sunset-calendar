"""Fetch every source, keep last week's data for a source that fails,
and write data/versions.json, data/status.json and calendar.ics."""
import json
import sys
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from . import ics, sources
from .text import flatten

UA = "api-sunset-calendar/0.1 (+https://github.com/jesusborobia3/api-sunset-calendar)"


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def collect(previous, fetcher=fetch, today=None):
    """Return (entries, status). A failing source keeps its previous entries."""
    today = today or date.today()
    prev_by_src = {}
    for e in previous:
        prev_by_src.setdefault(e.get("source_id"), []).append(e)
    entries, status = [], {}
    for sid, (url, parser) in sources.SOURCES.items():
        try:
            got = parser(flatten(fetcher(url)))
            prev_v = {o["version"]: o for o in prev_by_src.get(sid, [])}
            for e in got:
                e["source_id"] = sid
                e["checked"] = today.isoformat()
                # When was this sunset date (or its absence) first seen? Feeds the RSS.
                o = prev_v.get(e["version"])
                if o and o.get("sunset") == e["sunset"] and o.get("sunset_seen"):
                    e["sunset_seen"] = o["sunset_seen"]
                else:
                    e["sunset_seen"] = today.isoformat()
                    if o and o.get("sunset") and o.get("sunset") != e["sunset"]:
                        e["previous_sunset"] = o["sunset"]
            # Retired versions drop off the official page: keep them as history.
            current = {e["version"] for e in got}
            for old in prev_by_src.get(sid, []):
                if old["version"] not in current:
                    old = dict(old, removed_from_source=old.get("removed_from_source") or today.isoformat())
                    got.append(old)
            entries += got
            status[sid] = {"ok": True, "count": len(got), "checked": today.isoformat()}
        except Exception as exc:  # noqa: BLE001 - any failure keeps old data
            kept = prev_by_src.get(sid, [])
            entries += kept
            status[sid] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300],
                           "count": len(kept), "checked": today.isoformat()}
    entries.sort(key=lambda e: (e["sunset"] or "9999", e["platform"], e["version"]))
    return entries, status


def main(root="."):
    root = Path(root)
    data = root / "data"
    data.mkdir(exist_ok=True)
    vfile = data / "versions.json"
    previous = json.loads(vfile.read_text()) if vfile.exists() else []
    entries, status = collect(previous)
    vfile.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n")
    (data / "status.json").write_text(json.dumps(
        {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "sources": status}, indent=1) + "\n")
    (root / "calendar.ics").write_text(ics.render(entries), newline="")
    bad = [k for k, v in status.items() if not v["ok"]]
    print(f"{len(entries)} versions; failed sources: {bad or 'none'}")
    return 1 if len(bad) == len(status) else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
