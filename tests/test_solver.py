import gzip
import json
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from krillion8.__main__ import already_saved, publish, puzzle_day, solve, valid_record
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

    def test_backfill_attempts_all_dates_and_reports_old_failures(self):
        from krillion8 import __main__ as cli
        calls = []

        def fake_solve_day(day, args):
            calls.append(day)
            if day == "2020-01-03":
                raise Unavailable("mirror mismatch")
            return True

        stderr = StringIO()
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(cli, "solve_day", side_effect=fake_solve_day), \
             patch.object(sys, "argv", ["krillion8", "--date", "2020-01-05", "--backfill", "3",
                                         "--log", f"{directory}/events.json"]), \
             redirect_stderr(stderr):
            with self.assertRaisesRegex(Unavailable, "Backfill incomplete for 2020-01-03"):
                cli.main()
        self.assertEqual(calls, ["2020-01-05", "2020-01-04", "2020-01-03", "2020-01-02"])
        self.assertIn("Backfill failed for 2020-01-03: mirror mismatch", stderr.getvalue())

    def test_backfill_continues_when_target_fails_and_reports_target_error(self):
        from krillion8 import __main__ as cli
        calls = []

        def fake_solve_day(day, args):
            calls.append(day)
            raise Unavailable(f"unavailable: {day}")

        with patch.object(cli, "solve_day", side_effect=fake_solve_day), \
             patch.object(sys, "argv", ["krillion8", "--date", "2020-01-05", "--backfill", "2"]), \
             redirect_stderr(StringIO()):
            with self.assertRaisesRegex(Unavailable, "unavailable: 2020-01-05"):
                cli.main()
        self.assertEqual(calls, ["2020-01-05", "2020-01-04", "2020-01-03"])

    def test_backfill_persists_solutions_lessons_and_skips_saved_dates(self):
        from krillion8 import __main__ as cli
        days = ["2020-01-05", "2020-01-04", "2020-01-03"]

        def fake_puzzle(day):
            prompts = [f"{day} q{n}" for n in range(1, 8)]
            return prompts, [{"answer": 100} for _ in prompts], {"grading": "https://example.org/"}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "out"
            with patch.object(cli, "load_puzzle", side_effect=fake_puzzle) as load, \
                 patch.object(cli, "candidates", return_value=[("answer", "Wikipedia")]), \
                 patch.object(cli, "eligible", return_value=[]), \
                 patch.object(cli, "prior_lessons", return_value=[]), \
                 patch.object(sys, "argv", ["krillion8", "--date", "2020-01-05", "--backfill", "2",
                                             "--output", str(output), "--state", str(root / "state"),
                                             "--cache", str(root / "cache")]), \
                 redirect_stdout(StringIO()):
                cli.main()
                self.assertEqual(load.call_count, 3)
                cli.main()
                self.assertEqual(load.call_count, 3)
            lessons = json.loads((root / "state" / "lessons.json").read_bytes())
            self.assertEqual(set(lessons), set(days))
            for day in days:
                record = json.loads((output / f"{day}.json").read_bytes())
                self.assertTrue(valid_record(record, day))
                self.assertEqual(record["total"], 700)

    def test_solve_day_logs_invalid_existing_record_failure(self):
        from krillion8 import __main__ as cli
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "out"
            output.mkdir()
            (output / "2020-01-04.json").write_text('{"date": "wrong"}')
            args = SimpleNamespace(output=output, state=Path(directory) / "state",
                                   cache=Path(directory) / "cache",
                                   log=Path(directory) / "events.json")
            with self.assertRaises(Unavailable):
                cli.solve_day("2020-01-04", args)
            event, = json.loads(args.log.read_bytes())
            self.assertEqual((event["date"], event["event"]), ("2020-01-04", "failed"))

    def test_backfill_plan_starts_after_latest_archive_and_honors_horizon(self):
        from krillion8 import __main__ as cli
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            for day in ("2026-11-30", "2026-12-07", "2026-12-08"):
                (output / f"{day}.json").write_text("{}")
            self.assertEqual(cli.backfill_dates("2026-12-11", 30, output),
                             ["2026-12-11", "2026-12-10", "2026-12-09"])
            self.assertEqual(cli.backfill_dates("2026-12-11", 1, output),
                             ["2026-12-11", "2026-12-10"])
            self.assertEqual(cli.backfill_dates("2026-12-08", 30, output), ["2026-12-08"])
            self.assertEqual(cli.backfill_dates("2026-12-11", 0, output), ["2026-12-11"])
            self.assertEqual(cli.backfill_dates("2026-12-11", 2, output / "missing"),
                             ["2026-12-11", "2026-12-10", "2026-12-09"])

    def test_cli_rejects_oversized_backfill_window(self):
        from krillion8 import __main__ as cli
        with patch.object(sys, "argv", ["krillion8", "--backfill", "31"]), \
             redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as error:
                cli.main()
        self.assertEqual(error.exception.code, 2)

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
