# Case study: automated weekly ops report for a YouTube channel

> DRAFT. Every `[ ]` is a real number to fill in after measuring. Do not publish with placeholders or guesses.

## The problem

Clarity Ideas is a faceless YouTube channel on psychology and productivity, run by one person. Each video goes through scripting, voiceover, editing and scheduling. Answering "how did this week go?" meant opening YouTube Studio, scrolling the Notion board and comparing the two by hand.

- A manual check took **[ ] minutes** a week. Measure this once with a timer before switching the automation on.
- It got skipped in busy weeks, which were exactly the weeks when something was stuck.
- Notion and YouTube drifted apart: videos went live without their Notion row being updated, so the board stopped matching reality.
- There was no week-over-week view. YouTube's public stats are lifetime totals, so "views this week" took manual arithmetic.

## What I built

A scheduled Python job that writes and sends the report every Monday at 07:00 with no input from me.

- **Sources:** the Notion content pipeline database (stage, publish date, hours spent) and the YouTube Data API v3 (channel totals plus stats for every upload).
- **Snapshots:** each run saves a JSON snapshot to the repo. The next run diffs against it to get real weekly gains, since the API only provides totals.
- **Metrics in code, with tests:** output vs target, views and subscriber gains, top videos by weekly gain, stage moves, items stuck 7+ days, hours per video, and a data check that flags any mismatch between Notion and YouTube.
- **Delivery:** an HTML email with a green/amber/red status, a Markdown archive in the repo, and an optional Slack post.
- **Stack:** Python standard library, GitHub Actions cron, Notion API, YouTube Data API. $0 a month, no servers, no third-party automation platform.

Screenshot: `reports/demo/30-11-2026-weekly-ops-report.html` (replace with a real week once one exists).

## The result

| Metric | Before | After |
|---|---|---|
| Time to produce the weekly report | [ ] min | 0 min (runs in [ ] s) |
| Weeks the report was skipped | [ ] of last [ ] | 0 |
| Notion/YouTube mismatches caught | not tracked | [ ] in first [ ] weeks |
| Videos found stuck before they slipped | not tracked | [ ] |
| Running cost | n/a | $0/month |

**Time saved:** [ ] min/week x 52 = **[ ] hours/year**. The report footer tracks this live from `data/runs.csv`.

> As of 30-11-2026 the manual baseline (30 min) and the per-video hours in Notion are estimates, not measurements. Either time one manual check and update `config.json`, or describe the figure as an estimate when publishing.

## What I'd offer a client

The same pattern works for any small business whose operations live in Notion or Google Sheets and whose results live in another tool, such as Stripe, Shopify, a CRM or a booking system. Swap the two adapters, keep the snapshot, metrics and delivery layers. Typical build time: [ ] days.
