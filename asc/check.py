"""sunset-check: find API versions pinned in a codebase and warn before they retire.

    python -m asc.check [path] [--data versions.json] [--warn-days 90] [--fail-days 0]

Each finding is printed as a GitHub annotation (::error / ::warning / ::notice)
and summarised in $GITHUB_STEP_SUMMARY when it exists. Exit code 1 when any
pinned version is retired or within --fail-days of its sunset (--fail-days -1
never fails).
"""
import argparse
import bisect
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "vendor", "dist", "build", ".venv", "venv",
             "__pycache__", ".tox", ".mypy_cache", "site-packages", "coverage"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip", ".gz", ".tar",
            ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3", ".lock", ".min.js",
            ".map", ".svg", ".webp", ".so", ".dll", ".exe", ".jar", ".class", ".pyc"}
MAX_BYTES = 1_000_000

SHOPIFY_MONTHS = {"January": "01", "April": "04", "July": "07", "October": "10"}
SHOPIFY_SDK = re.compile(r"""\bapiVersion['"]?\s*:\s*ApiVersion\.(January|April|July|October)([0-9]{2})\b""")

# (source_id, regex, context): the first group is the version, except for
# Shopify SDK enums, which split the month and year. When `context`
# is set, the pattern only counts in files that also contain that word, so a
# bare `api_version = "2025-04"` is only read as Shopify inside Shopify code.
I = re.I
PATTERNS = [
    ("shopify", re.compile(r"/admin/api/(\d{4}-\d{2})/"), None),
    ("shopify", re.compile(r"/api/(\d{4}-\d{2})/graphql\.json"), None),
    ("shopify", re.compile(r"SHOPIFY_API_VERSION['\"]?\s*[:=]\s*['\"](\d{4}-\d{2})['\"]", I), None),
    ("shopify", re.compile(r"api_?version['\"]?\s*[:=]\s*['\"](\d{4}-\d{2})['\"]", I), "shopify"),
    ("shopify", SHOPIFY_SDK, "shopify"),
    ("linkedin", re.compile(r"LinkedIn-Version['\"]?\s*[:,=]\s*['\"]?(\d{6})\b", I), None),
    ("github", re.compile(r"X-GitHub-Api-Version['\"]?\s*[:,=]\s*['\"]?(\d{4}-\d{2}-\d{2})\b", I), None),
    ("google_ads", re.compile(r"googleads\.googleapis\.com/v(\d+)\b"), None),
    ("google_ads", re.compile(r"google[./]ads[./]googleads[./]v(\d+)\b"), None),
    ("google_ads", re.compile(r"\bgoogleads[./]v(\d+)\b"), None),
    ("google_ads", re.compile(r"\bversion\s*[:=]\s*['\"]v(\d{1,3})['\"]"), "googleads"),
    ("ad_manager", re.compile(r"/apis/ads/publisher/v(\d{6})\b"), None),
    ("ad_manager", re.compile(r"\b(?:dfp|ad_?manager)\w*[./:\s'\"=]+v(\d{6})\b", I), None),
    ("ad_manager", re.compile(r"\bversion\s*[:=]\s*['\"]v(\d{6})['\"]"), "ad_manager"),
    ("klaviyo", re.compile(r"\brevision['\"]?\s*[:=,]\s*['\"](\d{4}-\d{2}-\d{2})(?:\.pre)?['\"]", I), "klaviyo"),
    ("dv360", re.compile(r"displayvideo\.googleapis\.com/v(\d+)\b"), None),
    ("dv360", re.compile(r"\(\s*['\"]displayvideo['\"]\s*,\s*['\"]v(\d+)['\"]"), None),
    ("cm360", re.compile(r"(?:dfareporting\.googleapis\.com|/dfareporting)/v(\d+)\b"), None),
    ("cm360", re.compile(r"\(\s*['\"]dfareporting['\"]\s*,\s*['\"]v(\d+)['\"]"), None),
]
V_PREFIX = {"google_ads", "ad_manager", "dv360", "cm360"}


def _key(sid, version):
    """Sortable key so that v9 < v23 and 2025-04 < 2026-01."""
    v = version.lstrip("v")
    return int(v) if sid in V_PREFIX and v.isdigit() else v


def iter_files(root, exclude=()):
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            p = Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if any(rel.startswith(x.rstrip("/") + "/") or rel == x for x in exclude):
                continue
            low = name.lower()
            if any(low.endswith(e) for e in SKIP_EXT):
                continue
            try:
                if p.stat().st_size > MAX_BYTES:
                    continue
                text = p.read_text("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            yield rel, text


def scan(root, exclude=()):
    """Return a list of {source_id, version, file, line, match}."""
    found = []
    for rel, text in iter_files(root, exclude):
        low = text.lower()
        lines = None
        for sid, rx, ctx in PATTERNS:
            if ctx and ctx not in low:
                continue
            for m in rx.finditer(text):
                if lines is None:
                    lines = [0] + [i + 1 for i, c in enumerate(text) if c == "\n"]
                line = bisect.bisect_right(lines, m.start())
                version = m.group(1)
                if rx is SHOPIFY_SDK:
                    version = f"20{m.group(2)}-{SHOPIFY_MONTHS[version]}"
                if sid in V_PREFIX:
                    version = "v" + version
                found.append({"source_id": sid, "version": version, "file": rel,
                              "line": line, "match": m.group(0)})
    # Same place matched by two patterns: keep one.
    seen, out = set(), []
    for f in found:
        k = (f["source_id"], f["version"], f["file"], f["line"])
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


def assess(findings, entries, today, warn_days=90, fail_days=0):
    """Add level (error/warning/notice/ok), days and the calendar record to each finding."""
    by_src = {}
    for e in entries:
        by_src.setdefault(e["source_id"], {})[e["version"]] = e
    for f in findings:
        known = by_src.get(f["source_id"], {})
        e = known.get(f["version"])
        f["entry"] = e
        f["days"] = None
        if e is None:
            oldest = min(known, key=lambda v: _key(f["source_id"], v)) if known else None
            if oldest and _key(f["source_id"], f["version"]) < _key(f["source_id"], oldest):
                f["state"] = "retired"
                f["why"] = f"older than {oldest}, the oldest version on the official page"
            else:
                f["state"] = "unknown"
                f["why"] = "not in the calendar"
        elif not e.get("sunset"):
            f["state"] = "unscheduled"
            f["why"] = "no sunset date announced"
        else:
            days = (date.fromisoformat(e["sunset"]) - today).days
            f["days"] = days
            month = " (month only: counted from the 1st)" if e.get("precision") == "month" else ""
            if days < 0:
                f["state"] = "retired"
                f["why"] = f"retired on {e['sunset']}{month}"
            else:
                f["state"] = "soon" if days <= warn_days else "ok"
                when = "today" if days == 0 else f"in {days} day" + ("" if days == 1 else "s")
                f["why"] = f"sunset {e['sunset']}, {when}{month}"
        retired = f["state"] == "retired"
        failing = fail_days >= 0 and (retired or (f["days"] is not None and f["days"] <= fail_days))
        if failing:
            f["level"] = "error"
        elif retired or f["state"] == "soon":
            f["level"] = "warning"
        elif f["state"] in ("unknown",):
            f["level"] = "notice"
        else:
            f["level"] = "ok"
    return findings


NAMES = {"shopify": "Shopify", "linkedin": "LinkedIn", "github": "GitHub REST",
         "google_ads": "Google Ads", "ad_manager": "Google Ad Manager", "klaviyo": "Klaviyo",
         "dv360": "Display & Video 360", "cm360": "Campaign Manager 360"}


def _ann(s):
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def annotations(findings):
    out = []
    for f in findings:
        if f["level"] == "ok":
            continue
        title = f"{NAMES.get(f['source_id'], f['source_id'])} {f['version']}"
        out.append(f"::{f['level']} file={_ann(f['file'])},line={f['line']},title={_ann(title)}::"
                   f"{_ann(title + ': ' + f['why'])}")
    return out


def summary(findings, today):
    rows = sorted(findings, key=lambda f: ({"error": 0, "warning": 1, "notice": 2, "ok": 3}[f["level"]],
                                           f["days"] if f["days"] is not None else 10**6))
    icon = {"error": "🔴", "warning": "🟠", "notice": "⚪", "ok": "🟢"}
    lines = [f"## API version sunsets ({today.isoformat()})", ""]
    if not rows:
        lines.append("No pinned API versions found.")
        return "\n".join(lines) + "\n"
    lines += ["| | API | Version | Where | Status |", "|---|---|---|---|---|"]
    for f in rows:
        lines.append(f"| {icon[f['level']]} | {NAMES.get(f['source_id'], f['source_id'])} | `{f['version']}` "
                     f"| `{f['file']}:{f['line']}` | {f['why']} |")
    lines += ["", "Dates: [api-sunset-calendar](https://jesusborobia3.github.io/api-sunset-calendar/)."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(prog="sunset-check")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--data", default=str(here / "data" / "versions.json"))
    ap.add_argument("--warn-days", type=int, default=90)
    ap.add_argument("--fail-days", type=int, default=0,
                    help="fail if a version is retired or retires within N days; -1 never fails")
    ap.add_argument("--exclude", default="", help="comma-separated paths to skip")
    ap.add_argument("--today", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--json", action="store_true", help="print findings as JSON instead")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    entries = json.loads(Path(a.data).read_text("utf-8"))
    exclude = [x.strip() for x in a.exclude.split(",") if x.strip()]
    findings = assess(scan(a.path, exclude), entries, today, a.warn_days, a.fail_days)
    # Annotations need paths relative to the repo root (the working directory).
    base = os.path.relpath(a.path)
    if base != ".":
        for f in findings:
            f["file"] = Path(os.path.normpath(os.path.join(base, f["file"]))).as_posix()
    if a.json:
        print(json.dumps([{k: v for k, v in f.items() if k != "entry"} for f in findings], indent=1))
    else:
        for line in annotations(findings):
            print(line)
        print(summary(findings, today))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(summary(findings, today))
    if os.environ.get("GITHUB_OUTPUT"):
        n = {lv: sum(1 for f in findings if f["level"] == lv) for lv in ("error", "warning", "notice")}
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"found={len(findings)}\nerrors={n['error']}\nwarnings={n['warning']}\n")
    return 1 if any(f["level"] == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
