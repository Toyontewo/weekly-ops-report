import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from ops_report import metrics, render, snapshot
from ops_report.sources.notion import extract_video_id, parse_page

ROOT = Path(__file__).resolve().parent.parent
CFG = {"channel_name": "Clarity Ideas", "weekly_publish_target": 2, "stuck_after_days": 7, "top_videos": 3}
TODAY = date(2026, 11, 30)


def load(name):
    return json.loads((ROOT / "fixtures" / name).read_text())


class MetricsTest(unittest.TestCase):
    def setUp(self):
        self.m = metrics.compute(load("demo_curr.json"), load("demo_prev.json"), CFG, TODAY)

    def test_week_window(self):
        self.assertEqual(self.m["week_start"], date(2026, 11, 23))
        self.assertEqual(self.m["week_end"], date(2026, 11, 29))

    def test_output_vs_target(self):
        self.assertEqual(self.m["output"], {"shipped": 2, "target": 2, "met": True})

    def test_channel_deltas(self):
        self.assertEqual(self.m["channel"]["views_delta"], 6620)
        self.assertEqual(self.m["channel"]["subscribers_delta"], 56)

    def test_top_videos_ranked_by_weekly_gain(self):
        top = [(v["title"], v["gained"]) for v in self.m["top_videos"]]
        self.assertEqual(top[0], ("Why Your Brain Loves Procrastination", 2140))
        self.assertEqual(top[1], ("Dopamine Detox Is a Myth", 1280))

    def test_stage_moves_and_new_rows(self):
        moves = {(x["title"], x["from"], x["to"]) for x in self.m["pipeline"]["moves"]}
        self.assertIn(("Sunk Cost Fallacy in Daily Life", "Scripting", "Voiceover"), moves)
        self.assertIn(("The 2-Minute Rule, Explained", "Editing", "Published"), moves)
        self.assertEqual([r["title"] for r in self.m["pipeline"]["added"]], ["Parkinson's Law"])

    def test_stuck_items(self):
        stuck = [(r["title"], r["idle_days"]) for r in self.m["pipeline"]["stuck"]]
        self.assertEqual(stuck, [("Decision Fatigue", 15), ("Atomic Habits vs Tiny Habits", 11)])

    def test_data_checks_catch_missing_link(self):
        joined = " ".join(self.m["checks"])
        self.assertIn('"The 2-Minute Rule, Explained" is Published in Notion but has no Video ID', joined)
        self.assertIn('Upload "The 2-Minute Rule, Explained" is not linked', joined)

    def test_hours(self):
        self.assertEqual(self.m["time"]["hours_shipped_week"], 11.5)
        self.assertEqual(self.m["time"]["avg_hours_per_video"], 6.1)

    def test_status_amber_when_stuck_or_dirty(self):
        self.assertEqual(self.m["status"], "amber")

    def test_first_run_has_no_deltas(self):
        m = metrics.compute(load("demo_curr.json"), None, CFG, TODAY)
        self.assertFalse(m["has_baseline"])
        self.assertIsNone(m["channel"]["views_delta"])
        self.assertIn("all-time", m["top_basis"])
        self.assertIn("baseline", m["summary"][1])

    def test_red_when_nothing_shipped(self):
        curr = load("demo_curr.json")
        curr["videos"] = {k: v for k, v in curr["videos"].items() if v["published_at"] < "2026-11-23"}
        m = metrics.compute(curr, load("demo_prev.json"), CFG, TODAY)
        self.assertEqual(m["status"], "red")


class RenderTest(unittest.TestCase):
    def test_renders_both_formats(self):
        m = metrics.compute(load("demo_curr.json"), load("demo_prev.json"), CFG, TODAY)
        md = render.markdown(m, "footer")
        html = render.html(m, "footer")
        self.assertIn("23-11-2026 to 29-11-2026", md)
        self.assertIn("| Channel views | 90,830 | +6,620 |", md)
        self.assertIn("Parkinson&#x27;s Law", html)  # escaped
        self.assertTrue(render.subject(m).startswith("[AMBER]"))


class NotionParseTest(unittest.TestCase):
    def test_video_id_forms(self):
        for raw in ["aB3dE5fG7hJ", "https://www.youtube.com/watch?v=aB3dE5fG7hJ&t=3",
                    "https://youtu.be/aB3dE5fG7hJ", "https://youtube.com/shorts/aB3dE5fG7hJ"]:
            self.assertEqual(extract_video_id(raw), "aB3dE5fG7hJ", raw)
        self.assertIsNone(extract_video_id("not a video"))
        self.assertIsNone(extract_video_id(""))

    def test_parse_page(self):
        page = {
            "object": "page", "id": "abc", "last_edited_time": "2026-11-29T10:00:00.000Z",
            "properties": {
                "Title": {"type": "title", "title": [{"plain_text": "Parkinson's "}, {"plain_text": "Law"}]},
                "Stage": {"type": "select", "select": {"name": "Scripting"}},
                "Topic": {"type": "select", "select": None},
                "Publish date": {"type": "date", "date": {"start": "2026-12-05", "end": None}},
                "Video ID": {"type": "rich_text", "rich_text": [{"plain_text": "https://youtu.be/aB3dE5fG7hJ"}]},
                "Hours spent": {"type": "number", "number": 1.5},
            },
        }
        r = parse_page(page)
        self.assertEqual(r["title"], "Parkinson's Law")
        self.assertEqual(r["stage"], "Scripting")
        self.assertIsNone(r["topic"])
        self.assertEqual(r["publish_date"], "2026-12-05")
        self.assertEqual(r["video_id"], "aB3dE5fG7hJ")
        self.assertEqual(r["hours"], 1.5)


class SnapshotTest(unittest.TestCase):
    def test_prefers_week_old_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            for day in ["2026-11-16", "2026-11-23", "2026-11-28"]:
                snapshot.save({"taken_at": day}, d, date.fromisoformat(day))
            self.assertEqual(snapshot.load_previous(d, TODAY)["taken_at"], "2026-11-23")
            self.assertIsNone(snapshot.load_previous(d, date(2026, 11, 1)))


if __name__ == "__main__":
    unittest.main()
