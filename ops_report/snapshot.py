"""Weekly snapshots. YouTube's API only returns lifetime totals, so
week-over-week numbers come from diffing this run against the last one.
Snapshots are committed back to the repo by the GitHub Action.
"""

import json
from datetime import date, timedelta
from pathlib import Path


def save(snap, directory, day):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{day.isoformat()}.json"
    path.write_text(json.dumps(snap, indent=2, sort_keys=True))
    return path


def load(path):
    return json.loads(Path(path).read_text())


def load_previous(directory, day, min_gap_days=6):
    """Latest snapshot at least `min_gap_days` old; falls back to the latest
    earlier one so a mid-week manual run still has something to compare to."""
    dated = []
    for p in Path(directory).glob("*.json"):
        try:
            d = date.fromisoformat(p.stem)
        except ValueError:
            continue
        if d < day:
            dated.append((d, p))
    if not dated:
        return None
    dated.sort()
    cutoff = day - timedelta(days=min_gap_days)
    old_enough = [x for x in dated if x[0] <= cutoff]
    return load((old_enough or dated)[-1][1])
