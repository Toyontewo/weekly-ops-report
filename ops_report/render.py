"""Renders the metrics dict as Markdown (archive, Slack) and HTML (email)."""

from html import escape

STATUS_COLOURS = {"green": "#1a7f37", "amber": "#b26b00", "red": "#c62828"}


def _n(v):
    return "n/a" if v is None else f"{v:,}"


def _s(v):
    return "n/a" if v is None else f"{v:+,}"


def _dmy(d):
    return d.strftime("%d-%m-%Y") if d else ""


def _h(v):
    return "n/a" if v is None else f"{v:g} h"


def _sections(m, footer):
    """Format-neutral structure: list of (heading, blocks). A block is
    ("p", text) | ("ul", [text]) | ("table", headers, rows)."""
    ch, pl, t = m["channel"], m["pipeline"], m["time"]
    s = []

    s.append(("Summary", [("ul", m["summary"])]))

    out_rows = [[_dmy(u["published"]), u["title"], _n(u["views"])] for u in m["uploads"]]
    s.append(("Output", [
        ("p", f"{m['output']['shipped']} uploaded vs a target of {m['output']['target']}."),
        ("table", ["Published", "Video", "Views so far"], out_rows) if out_rows else ("p", "No uploads this week."),
    ]))

    perf = [("table", ["", "Total", "This week"], [
        ["Subscribers", _n(ch["subscribers"]), _s(ch["subscribers_delta"])],
        ["Channel views", _n(ch["views"]), _s(ch["views_delta"])],
    ])]
    if m["top_videos"]:
        perf.append(("p", f"Top videos by {m['top_basis']}:"))
        perf.append(("table", ["Video", "Views", "Gained"],
                     [[v["title"], _n(v["views"]), _s(v["gained"])] for v in m["top_videos"]]))
    s.append(("Channel performance", perf))

    counts = [[k, str(v)] for k, v in pl["counts"].items() if v or k != "No stage"]
    pipe = [("table", ["Stage", "Videos"], counts)]
    if pl["moves"]:
        pipe.append(("p", "Moved this week:"))
        pipe.append(("ul", [f"{x['title']}: {x['from'] or 'none'} to {x['to'] or 'none'}" for x in pl["moves"]]))
    if pl["added"]:
        pipe.append(("p", "Added to the pipeline:"))
        pipe.append(("ul", [f"{r['title']} ({r.get('stage') or 'no stage'})" for r in pl["added"]]))
    if pl["stuck"]:
        pipe.append(("p", f"Stuck (no edits for {pl['stuck_after_days']}+ days):"))
        pipe.append(("ul", [f"{r['title']} ({r['stage']}, {r['idle_days']} days)" for r in pl["stuck"]]))
    if pl["upcoming"]:
        pipe.append(("p", "Due in the next 7 days:"))
        pipe.append(("ul", [f"{_dmy(r['publish'])}: {r['title']} ({r['stage']})" for r in pl["upcoming"]]))
    s.append(("Pipeline", pipe))

    s.append(("Time", [("table", ["", "Hours"], [
        ["Spent on videos shipped this week", _h(t["hours_shipped_week"])],
        ["Average per published video", _h(t["avg_hours_per_video"])],
        ["Logged on videos still in production", _h(t["hours_in_progress"])],
    ])]))

    if m["checks"]:
        s.append(("Data checks", [("ul", m["checks"])]))

    s.append(("", [("p", footer)]))
    return s


def _title(m):
    return f"{m['channel_name']} weekly ops report, {_dmy(m['week_start'])} to {_dmy(m['week_end'])}"


def subject(m):
    return f"[{m['status'].upper()}] {_title(m)}"


def markdown(m, footer):
    lines = [f"# {_title(m)}", "", f"Status: **{m['status'].upper()}**", ""]
    for heading, blocks in _sections(m, footer):
        if heading:
            lines += [f"## {heading}", ""]
        for b in blocks:
            if b[0] == "p":
                lines += [b[1] if heading else f"_{b[1]}_", ""]
            elif b[0] == "ul":
                lines += [f"- {x}" for x in b[1]] + [""]
            elif b[0] == "table":
                _, headers, rows = b
                cell = lambda x: str(x).replace("|", "\\|")
                lines.append("| " + " | ".join(cell(h) for h in headers) + " |")
                lines.append("|" + "---|" * len(headers))
                lines += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
                lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def html(m, footer):
    colour = STATUS_COLOURS.get(m["status"], "#555")
    font = "font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif"
    parts = [
        f'<div style="{font};max-width:640px;margin:0 auto;color:#1f2328;line-height:1.5">',
        f'<h1 style="font-size:20px;margin:0 0 6px">{escape(_title(m))}</h1>',
        f'<p style="margin:0 0 20px"><span style="background:{colour};color:#fff;padding:2px 10px;'
        f'border-radius:10px;font-size:12px;font-weight:600">{m["status"].upper()}</span></p>',
    ]
    td = "padding:6px 10px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top"
    for heading, blocks in _sections(m, footer):
        if heading:
            parts.append(f'<h2 style="font-size:15px;margin:24px 0 8px;border-bottom:2px solid #1f2328;'
                         f'padding-bottom:4px">{escape(heading)}</h2>')
        for b in blocks:
            if b[0] == "p":
                style = "margin:8px 0" if heading else "margin:28px 0 0;font-size:12px;color:#6b7280"
                parts.append(f'<p style="{style}">{escape(b[1])}</p>')
            elif b[0] == "ul":
                parts.append('<ul style="margin:4px 0 8px;padding-left:20px">'
                             + "".join(f"<li>{escape(x)}</li>" for x in b[1]) + "</ul>")
            elif b[0] == "table":
                _, headers, rows = b
                head = "".join(f'<th style="{td};font-size:12px;color:#6b7280">{escape(h)}</th>' for h in headers)
                body = "".join("<tr>" + "".join(f'<td style="{td}">{escape(str(c))}</td>' for c in r) + "</tr>"
                               for r in rows)
                parts.append(f'<table style="border-collapse:collapse;width:100%;font-size:14px">'
                             f"<tr>{head}</tr>{body}</table>")
    parts.append("</div>")
    return "<!doctype html><html><body style=\"margin:0;padding:24px;background:#fff\">" + "".join(parts) + "</body></html>"
