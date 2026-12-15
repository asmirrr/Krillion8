import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from krillion8 import research as r
from krillion8.sources import Unavailable


class ResearchTests(unittest.TestCase):
    def test_targeted_profession_query_and_first_missed_round(self):
        prompt = "Name a job where you use a flashlight"
        history = [dict(date="2026-12-01", total=85, rounds=[
            dict(prompt=prompt, points=85, candidateSource="Wikipedia")])]
        plan = r.plan([f"Name food {i}" for i in range(7)], history, [], "2026-12-02")
        self.assertIn(("Wikipedia", "occupations use flashlight workers", prompt), plan)

    def test_compositions_require_external_support_and_exact_grade(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            csv = "Job Title,Short Title,Title\n" + "Rail Worker,,Staff\nStreet Cleaner,,Staff\n" * 5
            (cache / "onet-31.csv").write_text(csv)
            self.assertIn(("rail cleaner", r.JOBS), list(r.catalogue_names(
                "O*NET combinations", cache, r.Budget(), "2026-12-01")))
            pending = {}
            with patch.object(r, "biological_terms", return_value=({"duck"}, {"wings"})), \
                 patch.object(r, "catalogue_names", return_value=[("Wood duck", "vocabulary")]):
                r.grade_catalogues([{"Wood duck wings": 85, "Wild duck wings": 100, "Wood duck outfit": 60}],
                                   ["Name an animal part"], {}, pending, cache, r.Budget(), "2026-12-01", "", [])
            self.assertEqual(set(pending), {"wood duck wings"})
            self.assertEqual(pending["wood duck wings"]["source"], "WordNet + Wiktionary")

    def test_plan_covers_current_prompts_and_learns_from_gaps(self):
        prompts = ["Name a river", "Name a plant species", "Name a book author", "Name a song",
                   "Name a company", "Name a car", "Name an actor"]
        rows = [dict(prompt="Name a dental procedure", points=60, ceiling=100, candidateSource="Wikipedia")]
        history = [dict(date="2026-12-01", total=60, rounds=rows)]
        first = r.plan(prompts, history, [], "2026-12-14")
        self.assertTrue(set(prompts + [rows[0]["prompt"]]).issubset({x[2] for x in first}))
        self.assertTrue({"GBIF", "Open Library", "Wikipedia"}.issubset({x[0] for x in first}))
        past = [dict(source=s, query=q, ok=True, date="2026-12-13") for s, q, _ in first]
        second = r.plan(prompts, history, past, "2026-12-14")
        self.assertFalse({t[:2] for t in first} & {t[:2] for t in second})
        self.assertLessEqual(len(second), r.MAX_QUERIES)

    def test_duplicate_rejection_provenance_grading_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            prompts = [f"Name item {n}" for n in range(7)]
            manifest = dict(mode="daily", game_id="2026-12-14",
                            prompts=[dict(round=i, prompt=p) for i, p in enumerate(prompts, 1)])
            table = [{"New name": 100}] * 7
            with patch.object(r, "records", return_value=[]), \
                 patch.object(r.Budget, "get", return_value=json.dumps(manifest).encode()), \
                 patch.object(r, "plan", return_value=[("Wikidata", "item", prompts[0])]), \
                 patch.object(r, "search", return_value=[(x, "https://www.wikidata.org/wiki/Q1")
                      for x in ("New name", "new NAME", "Existing")]) as search, \
                 patch.object(r, "load_puzzle", return_value=(prompts, table, {})), \
                 patch.object(r, "grade_catalogues"), \
                 patch.object(r, "candidates", return_value=[("existing", "Wikipedia")]):
                r.run("2026-12-14", folder, folder)
                before = (folder / "candidates.json").read_bytes()
                r.run("2026-12-14", folder, folder)
                self.assertEqual(search.call_count, 1)
                self.assertEqual(before, (folder / "candidates.json").read_bytes())
                candidate, = json.loads(before)
                self.assertEqual((candidate["grade"]["points"], candidate["source"], candidate["query"]),
                                 (100, "Wikidata", "item"))
                log, = json.loads((folder / "research.json").read_bytes())["runs"]
                self.assertEqual((log["duplicates"], log["baselineDuplicates"], log["verified"]), (1, 1, 1))

    def test_network_failure_separate_from_solver(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch.object(r.Budget, "get", side_effect=Unavailable("offline")), \
                 patch.object(r, "records", return_value=[]), self.assertRaises(SystemExit):
                r.run("2026-12-14", folder, folder)
            log = json.loads((folder / "research.json").read_bytes())["runs"][-1]
            self.assertEqual(log["status"], "failed")
            self.assertTrue(log["errors"])

    def test_request_cap_and_rate_limited_host(self):
        net = r.Budget()
        url = "https://example.org/resource"
        with patch.object(r, "urlopen", side_effect=HTTPError(url, 429, "limited", {}, None)) as fetch:
            with self.assertRaises(HTTPError):
                net.get(url)
            with self.assertRaises(Unavailable):
                net.get(url)
            net.requests = r.MAX_REQUESTS
            with self.assertRaises(Unavailable):
                net.get("https://example.com/")
            self.assertEqual(fetch.call_count, 1)
