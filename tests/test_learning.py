import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from krillion8.__main__ import solve
from krillion8.learning import eligible, performance, prior_lessons, record_event, remember_dive, save


class LearningTests(unittest.TestCase):
    def test_after_game_learning_is_only_eligible_on_later_dives(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "lessons.json"
            rows = solve(["Name an animal"], [{"missed": 100, "guessed": 60}], [("guessed", "Wikipedia")])
            record = dict(date="2026-12-14", rounds=rows, sources=dict(grading="https://example.org/"))
            remember_dive(path, record, [{"missed": 100, "guessed": 60}])
            self.assertEqual(prior_lessons(path, record["date"]), [])
            self.assertEqual([a for a, _ in prior_lessons(path, "9999-01-01")], ["guessed", "missed"])
            self.assertEqual(prior_lessons(path, "2026-12-15", datetime.fromisoformat("2000-01-01T05:00:00+00:00")), [])

    def test_verified_increment_and_rescued_round(self):
        tables = [{"Base": 60, "Extra": 100}, {"Extra": 85}, {"Base": 100, "Extra": 10}]
        rows = solve(["animal", "country", "brand"], tables,
                     [("Base", "Wikipedia"), ("Fake", "research/test"), ("Extra", "research/test")])
        self.assertEqual([r["points"] for r in rows], [100, 85, 100])
        self.assertEqual([r["baselinePoints"] for r in rows], [60, 0, 100])
        stats = performance([dict(date="2026-01-01", rounds=rows, total=285)])
        self.assertEqual(stats["totalGain"], 125)
        self.assertEqual(stats["sources"]["research/test"]["extraPoints"], 125)

    def test_future_and_post_publication_candidates_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pool.json"
            save(path, [dict(name=str(i), source="wiki", firstSeen=t)
                        for i, t in enumerate(["2026-12-09T04:00:00+00:00", "2026-12-09T08:00:00+00:00",
                                              "2026-12-10T06:00:00+00:00"])])
            self.assertEqual(eligible(path, "2026-12-09", datetime.fromisoformat("2026-12-09T05:00:00+00:00")),
                             [("0", "research/wiki")])
            path.write_text("[null]")
            self.assertEqual(eligible(path, "2026-12-09"), [])

    def test_durable_bounded_event_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "solver.json"
            for i in range(95):
                record_event(path, "2026-12-09", "failed", str(i))
            events = json.loads(path.read_bytes())
            self.assertEqual((len(events), events[0]["detail"], events[-1]["detail"]), (90, "5", "94"))

    def test_broken_monitoring_cannot_interrupt_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "solver.json"
            path.write_text("damaged")
            record_event(path, "2026-12-09", "retrieved")
            self.assertEqual(path.read_text(), "damaged")
