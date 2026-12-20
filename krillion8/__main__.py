import argparse
import json
import os
import sys
from collections import defaultdict
from itertools import chain
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

from .candidates import candidates
from .sources import SCORES, Unavailable, load_puzzle
from .learning import STATE, SOLUTIONS, eligible, prior_lessons, read, record_event, remember_dive, stamp


def puzzle_day(now):
    return now.astimezone(ZoneInfo("America/New_York")).date()


def solve(prompts, tables, guesses):
    # Index the verifier, then stream an independent candidate space through it.
    # Each round scores independently, so its highest verified hit is optimal
    # over the candidate space. Preserve the verifier's exact spelling.
    index = defaultdict(list)
    for n, table in enumerate(tables):
        for answer, points in table.items():
            index[answer.casefold()].append((n, answer, points))
    best = [None] * len(prompts)
    baseline = [0] * len(prompts)
    for guess, origin in guesses:
        for n, answer, points in index.get(guess.casefold(), ()):
            if not origin.startswith("research/"):
                baseline[n] = max(baseline[n], points)
            rank = (-points, len(answer), answer)
            if best[n] is None or rank < best[n][0]:
                best[n] = (rank, answer, origin)
    results = []
    for n, match in enumerate(best):
        if match is None:
            raise Unavailable(f"No verified candidate for round {n + 1}: {prompts[n]}")
        rank, answer, origin = match
        if tables[n].get(answer) != -rank[0]:
            raise Unavailable(f"Score verification failed for round {n + 1}")
        results.append(dict(round=n + 1, prompt=prompts[n], answer=answer,
                            points=-rank[0], candidateSource=origin, baselinePoints=baseline[n],
                            ceiling=max(tables[n].values())))
    return results


def valid_record(record, day):
    if not isinstance(record, dict) or record.get("date") != day:
        return False
    rows = record.get("rounds")
    return (isinstance(rows, list) and len(rows) == 7
            and all(isinstance(row, dict) and row.get("round") == n
                    and all(isinstance(row.get(k), str) and row[k].strip()
                            for k in ("prompt", "answer", "candidateSource"))
                    and row.get("points") in SCORES.values() for n, row in enumerate(rows, 1))
            and sum(row["points"] for row in rows) == record.get("total"))


def already_saved(path, day):
    if not path.exists():
        return False
    if not valid_record(json.loads(path.read_bytes()), day):
        raise Unavailable(f"Invalid existing record at {path}; inspect it before retrying")
    print(f"Already saved {day}")
    return True


def publish(record, directory):
    day = record["date"]
    if not valid_record(record, day):
        raise Unavailable("Refusing to publish an incomplete record")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{day}.json"
    with NamedTemporaryFile(dir=directory, delete=False) as temp:
        pending = Path(temp.name)
    try:
        pending.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            os.link(pending, path)  # Atomic create-only publication, including concurrent runs.
        except FileExistsError:
            already_saved(path, day)
    finally:
        pending.unlink(missing_ok=True)


def solve_day(day, args):
    path = args.output / f"{day}.json"
    try:
        if already_saved(path, day):
            return False
        prompts, tables, sources = load_puzzle(day)
        retrieved = stamp()
        record_event(args.log, day, "retrieved")
        archived = read(SOLUTIONS / f"{day}.json", {})
        cutoff = datetime.fromisoformat(archived["verifiedAt"]) if archived.get("verifiedAt") else None
        pool = eligible(args.state / "candidates.json", day, cutoff)
        past = prior_lessons(args.state / "lessons.json", day, cutoff)
        rounds = solve(prompts, tables, chain(candidates(day, args.cache), pool, past))
        record = dict(date=day, rounds=rounds, total=sum(r["points"] for r in rounds),
                      sources=sources, retrievedAt=retrieved, verifiedAt=stamp())
        publish(record, args.output)
        record_event(args.log, day, "solved", record["total"])
    except Exception as error:
        record_event(args.log, day, "failed", error)
        raise
    if args.output.resolve() == SOLUTIONS.resolve() or args.state != STATE:
        try:
            remember_dive(args.state / "lessons.json", record, tables)
        except (ValueError, TypeError, KeyError, AttributeError, OSError) as error:
            print(f"Post-solve learning failed: {error}")
            record_event(args.log, day, "learning failed", error)
    print(f"Verified {day}: seven rounds, {record['total']}/700")
    return True


def backfill_dates(day, backfill, directory):
    target = date.fromisoformat(day)
    days = [day]
    if backfill <= 0:
        return days
    saved = []
    for path in directory.glob("????-??-??.json"):
        try:
            saved.append(date.fromisoformat(path.stem))
        except ValueError:
            continue
    previous = [d for d in saved if d < target]
    start = target - timedelta(days=backfill)
    if previous:
        # Do not cross the latest archived solution: older holes are history,
        # not part of the current outage window.
        start = max(start, max(previous) + timedelta(days=1))
    current = target - timedelta(days=1)
    while current >= start:
        days.append(current.isoformat())
        current -= timedelta(days=1)
    return days


def main():
    parser = argparse.ArgumentParser(description="Solve and verify a dated Krillion Daily Dive.")
    parser.add_argument("--date", type=date.fromisoformat, help="Replay a released YYYY-MM-DD")
    parser.add_argument("--output", type=Path, default=Path("public/solutions"))
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    parser.add_argument("--state", type=Path, default=STATE)
    parser.add_argument("--backfill", type=int, default=0, metavar="DAYS",
                        help="Also solve missing dates from the previous DAYS days (0-30)")
    parser.add_argument("--log", type=Path, help="Persist operational events for automation")
    args = parser.parse_args()
    if not 0 <= args.backfill <= 30:
        parser.error("--backfill must be between 0 and 30")
    today = puzzle_day(datetime.now(timezone.utc))
    if args.date and args.date > today:
        parser.error("Choose a puzzle that has already opened in New York")
    day = (args.date or today).isoformat()
    days = backfill_dates(day, args.backfill, args.output)
    # Newest date first. Try every date before reporting so one bad archive
    # cannot hide later recovery attempts.
    failures = {}
    for offset, wanted in enumerate(days):
        try:
            solve_day(wanted, args)
        except Exception as error:
            failures[wanted] = error
            if offset:
                print(f"Backfill failed for {wanted}: {error}", file=sys.stderr)
    if day in failures:
        raise failures[day]
    if failures:
        first_day, first_error = next(iter(failures.items()))
        raise Unavailable(f"Backfill incomplete for {', '.join(failures)}: {first_error}")


if __name__ == "__main__":
    try:
        main()
    except (Unavailable, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"Krillion8: {error}")
