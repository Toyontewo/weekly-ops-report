"""Turns two snapshots (this week, last week) into report numbers.

Every number in the report is computed here, in plain code, so it is
testable and nothing is estimated.
"""

from datetime import date, datetime, timedelta

STAGES = ["Idea", "Scripting", "Voiceover", "Editing", "Scheduled", "Published"]
STAGE_ORDER = {s: i for i, s in enumerate(STAGES)}
IN_PRODUCTION = {"Scripting", "Voiceover", "Editing", "Scheduled"}


def _date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _datetime_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def compute(curr, prev, cfg, today):
    week_start = today - timedelta(days=7)

    def in_week(d):
        return d is not None and week_start <= d < today

    out = {
        "channel_name": cfg.get("channel_name", "Channel"),
        "week_start": week_start,
        "week_end": today - timedelta(days=1),
        "has_baseline": prev is not None,
        "prev_date": _datetime_date(prev["taken_at"]) if prev else None,
    }

    # Channel totals ---------------------------------------------------------
    ch = curr.get("channel", {})
    pch = (prev or {}).get("channel")

    def delta(key):
        if not pch or ch.get(key) is None or pch.get(key) is None:
            return None
        return ch[key] - pch[key]

    out["channel"] = {
        "subscribers": ch.get("subscribers"),
        "subscribers_delta": delta("subscribers"),
        "views": ch.get("views"),
        "views_delta": delta("views"),
    }

    # Per-video performance --------------------------------------------------
    videos = curr.get("videos", {})
    pvideos = (prev or {}).get("videos", {})
    perf = []
    for vid, v in videos.items():
        pub = _date(v.get("published_at"))
        before = pvideos.get(vid, {}).get("views")
        if prev is None:
            gained = None
        elif before is not None:
            gained = v["views"] - before
        elif pub and out["prev_date"] and pub >= out["prev_date"]:
            gained = v["views"]  # new since the last snapshot
        else:
            gained = None
        perf.append({
            "id": vid, "title": v["title"], "views": v["views"],
            "gained": gained, "published": pub, "new": in_week(pub),
        })

    top_n = cfg.get("top_videos", 3)
    if prev is not None:
        ranked = sorted((p for p in perf if p["gained"] is not None), key=lambda p: p["gained"], reverse=True)
        out["top_basis"] = "views gained this week"
    else:
        ranked = sorted(perf, key=lambda p: p["views"], reverse=True)
        out["top_basis"] = "all-time views (first run, no baseline yet)"
    out["top_videos"] = ranked[:top_n]
    uploads = sorted((p for p in perf if p["new"]), key=lambda p: p["published"])
    out["uploads"] = uploads

    # Output vs target -------------------------------------------------------
    target = cfg.get("weekly_publish_target", 0)
    out["output"] = {"shipped": len(uploads), "target": target, "met": len(uploads) >= target}

    # Pipeline ---------------------------------------------------------------
    rows = curr.get("pipeline", {})
    prows = (prev or {}).get("pipeline", {})

    counts = {s: 0 for s in STAGES}
    for r in rows.values():
        key = r.get("stage") or "No stage"
        counts[key] = counts.get(key, 0) + 1

    moves, added = [], []
    if prev is not None:
        for pid, r in rows.items():
            old = prows.get(pid)
            if old is None:
                added.append(r)
            elif old.get("stage") != r.get("stage"):
                moves.append({"title": r["title"], "from": old.get("stage"), "to": r.get("stage")})
        moves.sort(key=lambda m: -STAGE_ORDER.get(m["to"], -1))

    stuck_days = cfg.get("stuck_after_days", 7)
    stuck = []
    for r in rows.values():
        if r.get("stage") not in IN_PRODUCTION:
            continue
        pd = _date(r.get("publish_date"))
        if r["stage"] == "Scheduled" and pd and pd >= today:
            continue  # waiting on purpose
        edited = _datetime_date(r.get("last_edited"))
        if edited and (today - edited).days >= stuck_days:
            stuck.append({**r, "idle_days": (today - edited).days})
    stuck.sort(key=lambda r: -r["idle_days"])

    upcoming = []
    for r in rows.values():
        pd = _date(r.get("publish_date"))
        if r.get("stage") != "Published" and pd and today <= pd < today + timedelta(days=7):
            upcoming.append({**r, "publish": pd})
    upcoming.sort(key=lambda r: r["publish"])

    out["pipeline"] = {
        "counts": counts,
        "in_production": sum(counts.get(s, 0) for s in IN_PRODUCTION),
        "moves": moves,
        "added": added,
        "stuck": stuck,
        "stuck_after_days": stuck_days,
        "upcoming": upcoming,
    }

    # Time -------------------------------------------------------------------
    published_week = [r for r in rows.values()
                      if r.get("stage") == "Published" and in_week(_date(r.get("publish_date")))]
    all_published_hours = [r["hours"] for r in rows.values()
                           if r.get("stage") == "Published" and r.get("hours") is not None]
    out["time"] = {
        "hours_shipped_week": round(sum(r["hours"] for r in published_week if r.get("hours") is not None), 1),
        "avg_hours_per_video": round(sum(all_published_hours) / len(all_published_hours), 1) if all_published_hours else None,
        "hours_in_progress": round(sum(r["hours"] for r in rows.values()
                                       if r.get("stage") in IN_PRODUCTION and r.get("hours") is not None), 1),
    }

    # Data checks: Notion and YouTube disagreeing ----------------------------
    checks = []
    linked = {r["video_id"] for r in rows.values() if r.get("video_id")}
    for r in rows.values():
        if r.get("stage") != "Published":
            continue
        if not r.get("video_id"):
            checks.append(f'"{r["title"]}" is Published in Notion but has no Video ID.')
        elif videos and r["video_id"] not in videos:
            checks.append(f'"{r["title"]}" has Video ID {r["video_id"]}, which is not on the channel.')
    for p in uploads:
        if p["id"] not in linked:
            checks.append(f'Upload "{p["title"]}" is not linked to any Notion row.')
    no_hours = [r["title"] for r in published_week if r.get("hours") is None]
    if no_hours:
        checks.append(f"No Hours spent logged for: {', '.join(no_hours)}.")
    out["checks"] = checks

    # Overall status ---------------------------------------------------------
    if target and len(uploads) == 0:
        status = "red"
    elif not out["output"]["met"] or stuck or checks:
        status = "amber"
    else:
        status = "green"
    out["status"] = status
    out["summary"] = _summary(out)
    return out


def _signed(n):
    return "n/a" if n is None else f"{n:+,}"


def _summary(m):
    o, ch, pl = m["output"], m["channel"], m["pipeline"]
    lines = []
    verdict = "target met" if o["met"] else f"{o['target'] - o['shipped']} short of target"
    noun = "video" if o["target"] == 1 else "videos"
    lines.append(f"Shipped {o['shipped']} of {o['target']} {noun} ({verdict}).")
    if m["has_baseline"]:
        lines.append(f"Channel: {_signed(ch['views_delta'])} views, {_signed(ch['subscribers_delta'])} subscribers this week.")
    else:
        lines.append("First run: this week's numbers are the baseline. Growth figures start next week.")
    stuck = len(pl["stuck"])
    lines.append(f"Pipeline: {pl['in_production']} in production, "
                 + (f"{stuck} stuck for {pl['stuck_after_days']}+ days." if stuck else "nothing stuck."))
    if m["checks"]:
        n = len(m["checks"])
        lines.append(f"{n} data issue{'s' if n != 1 else ''} to fix in Notion.")
    return lines
