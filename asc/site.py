"""Build the static site in site/ from data/versions.json and data/status.json.

site/index.html      upcoming sunsets, filter by API, past ones on demand, method
site/calendar.ics    every API
site/ics/<slug>.ics  one feed per API
site/feed.xml        RSS: one item each time a sunset date appears or changes
site/versions.csv    one row per version, with all fields from versions.json
site/data/           versions.json and status.json, as published
"""
import csv
import json
import re
import shutil
import sys
from datetime import date, datetime, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path

from . import ics

BASE = "https://jesusborobia3.github.io/api-sunset-calendar/"
REPO = "https://github.com/jesusborobia3/api-sunset-calendar"
PRECISION = {"day": "", "month": "month only", "rule": "expected (policy)", "unscheduled": ""}


def slug(api):
    return re.sub(r"[^a-z0-9]+", "-", api.lower()).strip("-")


def apis(entries):
    """API names in a stable order: by platform, then name."""
    seen = {}
    for e in entries:
        seen.setdefault(e["api"], e["platform"])
    return sorted(seen, key=lambda a: (seen[a], a))


def split(entries, today):
    t = today.isoformat()
    upcoming = [e for e in entries if e.get("sunset") and e["sunset"] >= t]
    unscheduled = [e for e in entries if not e.get("sunset")]
    past = [e for e in entries if e.get("sunset") and e["sunset"] < t]
    past.sort(key=lambda e: e["sunset"], reverse=True)
    return upcoming, unscheduled, past


def _row(e, today):
    s = e.get("sunset")
    if s:
        days = (date.fromisoformat(s) - today).days
        when = f"{s[:7]}" if e.get("precision") == "month" else s
        left = f"{days} days" if days >= 0 else "retired"
    else:
        when, left = "not announced", ""
    tag = PRECISION.get(e.get("precision"), "")
    tag_html = f' <span class="tag">{escape(tag)}</span>' if tag else ""
    note = escape(e.get("note") or "")
    return (f'<tr data-api="{slug(e["api"])}" data-sunset="{escape(s or "")}">'
            f'<td>{escape(e["api"])}</td><td><code>{escape(e["version"])}</code></td>'
            f'<td>{escape(when)}{tag_html}</td><td class="left">{left}</td>'
            f'<td class="note">{note} <a href="{escape(e["source"])}">source</a>'
            f' <span class="muted">read {escape(e.get("checked", ""))}</span></td></tr>')


def _table(rows, today, tid):
    body = "\n".join(_row(e, today) for e in rows) or '<tr><td colspan="5">None.</td></tr>'
    return (f'<table id="{tid}"><thead><tr><th>API</th><th>Version</th><th>Sunset</th>'
            f'<th>Left</th><th>Notes</th></tr></thead><tbody>\n{body}\n</tbody></table>')


CSS = """
body{font:16px/1.5 system-ui,sans-serif;max-width:68rem;margin:2rem auto;padding:0 1rem;color:#222}
h1{margin-bottom:.2rem}table{border-collapse:collapse;width:100%;margin:1rem 0}
th,td{text-align:left;padding:.35rem .5rem;border-bottom:1px solid #ddd;vertical-align:top}
th{background:#f4f4f4}.tag{font-size:.75rem;background:#fff3cd;padding:0 .3rem;border-radius:3px}
.muted,.note .muted{color:#777;font-size:.8rem}.note{font-size:.9rem}.left{white-space:nowrap}
tr.soon td.left{color:#b00020;font-weight:600}.hide{display:none}
.feeds a{margin-right:.8rem}fieldset{border:1px solid #ddd}label{margin-right:1rem;white-space:nowrap}
.bad{color:#b00020}
"""

JS = """
const boxes=[...document.querySelectorAll('input[name=api]')];
const today=new Date().toISOString().slice(0,10);
function apply(){
  const on=new Set(boxes.filter(b=>b.checked).map(b=>b.value));
  document.querySelectorAll('tbody tr[data-api]').forEach(tr=>{
    tr.classList.toggle('hide',!on.has(tr.dataset.api));
    const s=tr.dataset.sunset;
    if(s){const d=Math.round((Date.parse(s)-Date.parse(today))/864e5);
      const td=tr.querySelector('.left');
      if(tr.closest('#upcoming')){td.textContent=d>=0?d+' days':'retired';}
      tr.classList.toggle('soon',d>=0&&d<=90);}
  });
  history.replaceState(null,'',on.size===boxes.length?location.pathname:'#'+[...on].join(','));
}
const h=location.hash.slice(1);
if(h){const want=new Set(h.split(','));boxes.forEach(b=>b.checked=want.has(b.value));}
boxes.forEach(b=>b.addEventListener('change',apply));
document.getElementById('all').addEventListener('click',e=>{e.preventDefault();boxes.forEach(b=>b.checked=true);apply();});
document.getElementById('none').addEventListener('click',e=>{e.preventDefault();boxes.forEach(b=>b.checked=false);apply();});
apply();
"""


def render_index(entries, status, today):
    upcoming, unscheduled, past = split(entries, today)
    names = apis(entries)
    boxes = "".join(f'<label><input type="checkbox" name="api" value="{slug(a)}" checked> {escape(a)}</label>'
                    for a in names)
    feeds = "".join(f'<li>{escape(a)}: <a href="ics/{slug(a)}.ics">ics/{slug(a)}.ics</a></li>' for a in names)
    srcs = status.get("sources", {})
    bad = [k for k, v in srcs.items() if not v.get("ok")]
    health = (f'<p class="bad">Last run could not read: {escape(", ".join(bad))}. '
              f'Their dates are from the previous successful read.</p>' if bad else
              f'<p class="muted">All {len(srcs)} sources read correctly on {escape(status.get("generated", "")[:10])}.</p>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>API version sunset calendar</title>
<meta name="description" content="When each version of the Google Ads, Shopify, LinkedIn, GitHub, Klaviyo and other APIs stops working. ICS, RSS and JSON, read weekly from the official pages.">
<link rel="alternate" type="application/rss+xml" title="API sunset dates" href="feed.xml">
<style>{CSS}</style></head><body>
<h1>API version sunset calendar</h1>
<p>When each API version your integration pins stops working, read every week from the vendors' official pages.
{len(upcoming)} upcoming sunsets across {len(names)} APIs.</p>
<p class="feeds"><strong>Subscribe:</strong>
<a href="calendar.ics">calendar.ics (all)</a> <a href="feed.xml">RSS</a>
<a href="data/versions.json">versions.json</a> <a href="{REPO}">GitHub</a></p>
{health}
<fieldset><legend>APIs (<a href="#" id="all">all</a> · <a href="#" id="none">none</a>)</legend>{boxes}</fieldset>
<h2>Upcoming</h2>
<p class="muted">Red: 90 days or less. "month only": the vendor gave a month, not a day; the calendar shows it as a tentative event on the 1st.
"expected (policy)": computed from a published rule, not announced per version.</p>
{_table(upcoming, today, "upcoming")}
<h2>Current versions with no sunset announced</h2>
{_table(unscheduled, today, "unscheduled")}
<details><summary><h2 style="display:inline">Already retired ({len(past)})</h2></summary>
{_table(past, today, "past")}</details>
<h2>One calendar per API</h2>
<ul>{feeds}</ul>
<p>In Google Calendar: Other calendars → From URL, and paste the full link (for example <code>{BASE}calendar.ics</code>).
Outlook: Add calendar → Subscribe from web. Apple Calendar: File → New Calendar Subscription.</p>
<h2>Method</h2>
<ul>
<li>A GitHub Actions job reads each official page every Monday, parses the table and writes <code>versions.json</code>. Parsers are tested on saved copies of each page.</li>
<li>If a page fails to load or changes layout, that source keeps last week's dates and the note above says so. Nothing is guessed.</li>
<li>Versions that disappear from the official page after retiring stay here as history.</li>
<li>The RSS feed gets one item each time a sunset date first appears or changes.</li>
<li>The official page always wins: every row links to it with the date it was read.</li>
</ul>
<p class="muted"><a href="versions.csv">Download all versions (CSV)</a>.
Code MIT, data CC0. Missing an API? <a href="{REPO}/issues">Open an issue</a> or add a parser.
Built {escape(today.isoformat())}.</p>
<script>{JS}</script>
<script data-goatcounter="https://jesusbs14.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body></html>
"""


def render_rss(entries, limit=100):
    # Only dates that were news when first read: skip sunsets already past at that point.
    items = [e for e in entries if e.get("sunset") and e.get("sunset_seen")
             and e["sunset"] >= e["sunset_seen"]]
    items.sort(key=lambda e: e["sunset"])  # nearest first within the same day
    items.sort(key=lambda e: e["sunset_seen"], reverse=True)
    out = []
    for e in items[:limit]:
        seen = datetime.fromisoformat(e["sunset_seen"]).replace(tzinfo=timezone.utc)
        prev = f" (was {e['previous_sunset']})" if e.get("previous_sunset") else ""
        title = f"{e['api']} {e['version']}: sunset {e['sunset']}{prev}"
        desc = f"{e['api']} {e['version']} stops working on {e['sunset']}{prev}. {e.get('note') or ''}".strip()
        guid = f"{ics.uid(e)}/{e['sunset']}"
        out.append(f"<item><title>{escape(title)}</title><link>{escape(e['source'])}</link>"
                   f"<guid isPermaLink=\"false\">{escape(guid)}</guid>"
                   f"<pubDate>{format_datetime(seen)}</pubDate><description>{escape(desc)}</description></item>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel>'
            f"<title>API version sunset dates</title><link>{BASE}</link>"
            "<description>A new item each time an API version gets a sunset date or its date changes.</description>"
            + "".join(out) + "</channel></rss>\n")


def build(root=".", today=None):
    root = Path(root)
    today = today or date.today()
    entries = json.loads((root / "data" / "versions.json").read_text())
    sp = root / "data" / "status.json"
    status = json.loads(sp.read_text()) if sp.exists() else {}
    site = root / "site"
    if site.exists():
        shutil.rmtree(site)
    (site / "ics").mkdir(parents=True)
    (site / "data").mkdir()
    (site / "index.html").write_text(render_index(entries, status, today))
    (site / "feed.xml").write_text(render_rss(entries))
    with (site / "versions.csv").open("w", encoding="utf-8", newline="") as f:
        if entries:
            fields = sorted({key for entry in entries for key in entry})
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(entries)
    (site / "calendar.ics").write_text(ics.render(entries), newline="")
    for a in apis(entries):
        sub = [e for e in entries if e["api"] == a]
        (site / "ics" / f"{slug(a)}.ics").write_text(ics.render(sub, name=f"{a} sunsets"), newline="")
    for f in ("versions.json", "status.json"):
        if (root / "data" / f).exists():
            shutil.copy(root / "data" / f, site / "data" / f)
    (site / ".nojekyll").write_text("")
    return site


if __name__ == "__main__":
    print(build(*sys.argv[1:]))
