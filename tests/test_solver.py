import gzip
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from krillion8.__main__ import already_saved, publish, puzzle_day, solve
from krillion8.candidates import candidates
from krillion8.sources import Unavailable, load_puzzle


class SolverTests(unittest.TestCase):
    def test_archive_identity_bound_to_date_position_and_heading(self):
        from krillion8.sources import archive_prompts
        day = "2026-12-15"
        html = '<link rel="canonical" href="https://krillionanswers.com/today/">' + "".join(
            f'<h2><a href="/today/{day}/{i}/">Question {i}</a></h2>' for i in range(1, 8))
        metadata = '{"id":"daily:2026-12-15:p1","position":1,"question":"Question 1","slug":"original"}'
        _, _, identities = archive_prompts(day, lambda url: (html + metadata).encode())
        self.assertEqual(identities, {1: "original"})
        for malformed in [metadata.replace("Question 1", "Other"), metadata.replace("15:p1", "16:p1"),
                          metadata.replace("position\":1", "position\":3")]:
            self.assertFalse(archive_prompts(day, lambda url: (html + malformed).encode())[2])
        with self.assertRaises(Unavailable):
            archive_prompts(day, lambda url: html.replace("/7/", "/6/").encode())

    def test_search_maximizes_verified_points_and_ignores_unproposed_answers(self):
        tables = [{"Missed": 100, "Best": 85, "Other": 10}, {"Other": 100}]
        guesses = [(g, "Wikipedia") for g in ["absent", "OTHER", "BEST"]]
        rows = solve(["first", "second"], tables, guesses)
        self.assertEqual([(r["answer"], r["points"]) for r in rows], [("Best", 85), ("Other", 100)])

    def test_no_candidate_blocks_result(self):
        with self.assertRaises(Unavailable):
            solve(["one", "two"], [{"a": 10}, {"b": 10}], [("a", "Wikipedia")])

    def test_corpus_excludes_target_and_future_dives(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            history = [dict(date=d, prompts=[dict(tiers=[dict(picks=[d])])])
                       for d in ["2026-12-07", "2026-12-08", "2026-12-09"]]
            (cache / "history.json").write_text(json.dumps(history))
            (cache / "countries.json").write_text("[]")
            (cache / "enwiki-titles.gz").write_bytes(gzip.compress(b"page_title\nExample_(film)\n"))
            pool = [answer for answer, _ in candidates("2026-12-08", cache)]
            self.assertEqual(pool, ["2026-12-07", "Example (film)", "Example"])

    def test_concurrent_publish_is_create_only(self):
        day = "2026-11-30"
        rows = solve(["q"] * 7, [{"a": 10}] * 7, [("a", "Wikipedia")])
        records = [dict(date=day, rounds=rows, total=70, marker=i) for i in range(2)]
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(lambda r: publish(r, dest), records))
            path = dest / f"{day}.json"
            original = path.read_bytes()
            self.assertTrue(already_saved(path, day))
            publish(records[0], dest)
            self.assertEqual(original, path.read_bytes())
            with self.assertRaises(Unavailable):
                publish(dict(date=day, rounds=[], total=0), dest)
            self.assertEqual(list(dest.iterdir()), [path])

    def test_new_york_midnight_and_clock_changes(self):
        for instant, expected in [
            ("2026-12-10T04:59:59+00:00", "2026-12-09"), ("2026-12-10T05:00:00+00:00", "2026-12-10"),
            ("2026-07-10T03:59:59+00:00", "2026-07-09"), ("2026-07-10T04:00:00+00:00", "2026-07-10"),
            ("2026-03-08T07:00:00+00:00", "2026-03-08"), ("2026-11-01T06:00:00+00:00", "2026-11-01")
        ]:
            with self.subTest(instant=instant):
                self.assertEqual(puzzle_day(datetime.fromisoformat(instant)).isoformat(), expected)

    def test_manifest_date_mismatch(self):
        with patch("krillion8.sources.read_json", return_value=dict(mode="daily", rounds=7, game_id="old")):
            with self.assertRaises(Unavailable):
                load_puzzle("2026-12-09")

    def test_correspondence_and_table_completeness(self):
        day = "2026-12-09"
        base = f"https://krillion.vip/today/krillion-{day}-question/"
        metadata = dict(game_id=day, mode="daily", rounds=7,
                        prompts=[dict(round=n, prompt=f"Q{n}") for n in range(1, 8)])
        html = f'<link rel="canonical" href="{base}">' + "".join(
            f'<header><h3 id="p{n}-title">Q{n}</h3><p>2 accepted answers</p></header>'
            for n in range(1, 8))
        sheet = {"rare": [{"answer": "one"}, {"answer": "two"}]}
        for page, table in [(html.replace(">Q2<", ">Q3<"), sheet), (html, {"rare": sheet["rare"][:1]})]:
            with patch("krillion8.sources.read_json", side_effect=[metadata, table]), \
                 patch("krillion8.sources.download", return_value=page.encode()):
                with self.assertRaises(Unavailable):
                    load_puzzle(day)

    def test_transient_errors_retry_and_missing_date_fails(self):
        from io import BytesIO
        from urllib.error import HTTPError
        from krillion8.sources import download
        for status, attempts in [(503, 2), (404, 1)]:
            error = HTTPError("https://example.com", status, "error", {}, None)
            with patch("krillion8.sources.urlopen", side_effect=[error, BytesIO(b"ok")]) as fetch, \
                 patch("krillion8.sources.time.sleep"):
                if status == 503:
                    self.assertEqual(download("https://example.com"), b"ok")
                else:
                    with self.assertRaises(Unavailable):
                        download("https://example.com")
                self.assertEqual(fetch.call_count, attempts)
