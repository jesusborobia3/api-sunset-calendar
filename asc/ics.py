"""Render entries as an iCalendar feed (RFC 5545), one all-day event per sunset."""
from datetime import date, timedelta

PRODID = "-//api-sunset-calendar//EN"


def _esc(s):
    return (s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def _fold(line):
    out = []
    b = line.encode("utf-8")
    while len(b) > 75:
        cut = 75
        while (b[cut] & 0xC0) == 0x80:  # don't split a UTF-8 sequence
            cut -= 1
        out.append(b[:cut].decode())
        b = b" " + b[cut:]
    out.append(b.decode())
    return "\r\n".join(out)


def uid(e):
    return f"{e['platform']}-{e['api']}-{e['version']}".lower().replace(" ", "-") + "@api-sunset-calendar"


def render(entries, stamp="20260101T000000Z", name="API version sunsets"):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN",
             f"X-WR-CALNAME:{_esc(name)}", "REFRESH-INTERVAL;VALUE=DURATION:P1D"]
    for e in entries:
        if not e.get("sunset"):
            continue
        d = date.fromisoformat(e["sunset"])
        tentative = e.get("precision") == "month"
        summary = f"{e['api']} {e['version']} sunset" + (" (some day this month)" if tentative else "")
        rule = e.get("precision") == "rule"
        desc = (f"{e['api']} {e['version']} stops working on {e['sunset']}"
                + (" or any day of that month" if tentative else "")
                + (" (expected date, computed from the vendor's published policy)" if rule else "")
                + ". "
                + (e.get("note") or "") + f" Source: {e['source']}").strip()
        lines += ["BEGIN:VEVENT", f"UID:{uid(e)}", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{d:%Y%m%d}",
                  f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_esc(summary)}", f"DESCRIPTION:{_esc(desc)}",
                  f"URL:{e['source']}",
                  "STATUS:TENTATIVE" if tentative else "STATUS:CONFIRMED",
                  "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"
