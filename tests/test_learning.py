import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from krillion8.__main__ import solve
from krillion8.learning import eligible, performance, record_event, save


class LearningTests(unittest.TestCase):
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
