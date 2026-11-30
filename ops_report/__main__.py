"""Entry point.

    python -m ops_report             live run: fetch, snapshot, report, deliver
    python -m ops_report --dry-run   live fetch, writes report, sends nothing
    python -m ops_report --demo      fixture data, no keys needed, sends nothing
"""

import argparse
import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import deliver, metrics, render, snapshot

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = ["YOUTUBE_API_KEY", "YOUTUBE_CHANNEL_ID", "NOTION_TOKEN", "NOTION_DATA_SOURCE_ID"]


def load_env_file(path):
    """Minimal .env loader for local runs. CI uses repository secrets."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ops_report")
    ap.add_argument("--demo", action="store_true", help="use fixtures/ instead of live APIs")
    ap.add_argument("--dry-run", action="store_true", help="do not send email/Slack or save a snapshot")
    ap.add_argument("--date", help="report date YYYY-MM-DD (default: today in configured timezone)")
    args = ap.parse_args(argv)

    started = time.monotonic()
    cfg = json.loads((ROOT / "config.json").read_text())
    tz = timezone(timedelta(hours=cfg.get("utc_offset_hours", 0)))
    today = date.fromisoformat(args.date) if args.date else datetime.now(tz).date()
    mode = "demo" if args.demo else "live"

    if args.demo:
        curr = snapshot.load(ROOT / "fixtures" / "demo_curr.json")
        prev = snapshot.load(ROOT / "fixtures" / "demo_prev.json")
        today = date.fromisoformat(args.date or "2026-11-30")
        out_dir = ROOT / "reports" / "demo"
    else:
        load_env_file(ROOT / ".env")
        missing = [k for k in REQUIRED if not os.environ.get(k)]
        if missing:
            sys.exit(f"Missing environment variables: {', '.join(missing)}. See .env.example.")
        from .http import HttpError
        from .sources import notion, youtube
        try:
            channel, videos = youtube.fetch(os.environ["YOUTUBE_API_KEY"], os.environ["YOUTUBE_CHANNEL_ID"])
        except (HttpError, RuntimeError) as e:
            sys.exit(f"YouTube fetch failed. Check YOUTUBE_API_KEY and YOUTUBE_CHANNEL_ID.\n  {e}")
        try:
            pipeline = notion.fetch(os.environ["NOTION_TOKEN"], os.environ["NOTION_DATA_SOURCE_ID"])
        except HttpError as e:
            hint = (" The integration is not connected to the database: open it in Notion,"
                    " ... menu > Connections > add your integration." if "HTTP 404" in str(e) else "")
            sys.exit(f"Notion fetch failed.{hint}\n  {e}")
        curr = {"taken_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "channel": channel, "videos": videos, "pipeline": pipeline}
        prev = snapshot.load_previous(ROOT / "data" / "snapshots", today)
        if not args.dry_run:
            snapshot.save(curr, ROOT / "data" / "snapshots", today)
        out_dir = ROOT / "reports"

    m = metrics.compute(curr, prev, cfg, today)

    runs_csv = ROOT / "data" / "runs.csv"
    saved_h, runs = deliver.time_saved(runs_csv, cfg.get("manual_minutes_per_report"))
    elapsed = time.monotonic() - started
    source = "DEMO fixture data (not real channel numbers)" if args.demo else "YouTube Data API and Notion"
    footer = f"Generated automatically in {elapsed:.1f}s from {source}."
    if saved_h is not None:
        took = "was estimated at" if cfg.get("manual_minutes_is_estimate") else "took"
        footer += (f" Manual version {took} {cfg['manual_minutes_per_report']} min."
                   f" {runs} automated run{'s' if runs != 1 else ''} so far, about {saved_h} h saved.")

    md, html_doc = render.markdown(m, footer), render.html(m, footer)
    md_path, html_path = deliver.archive(md, html_doc, out_dir, today)

    sent = []
    if not (args.demo or args.dry_run):
        subj = render.subject(m)
        if deliver.email(subj, md, html_doc):
            sent.append("email")
        if deliver.slack(subj, m["summary"]):
            sent.append("slack")
        deliver.log_run(runs_csv, {
            "date": today.isoformat(), "mode": mode, "status": "ok",
            "seconds": f"{time.monotonic() - started:.1f}",
            "videos": len(curr["videos"]), "pipeline_rows": len(curr["pipeline"]),
            "delivered": "+".join(sent) or "archive",
        })

    print(f"[{m['status'].upper()}] {md_path.relative_to(ROOT)} | {html_path.relative_to(ROOT)}"
          f" | sent: {', '.join(sent) or 'nothing'}")
    for line in m["summary"]:
        print(f"  - {line}")


if __name__ == "__main__":
    main()
