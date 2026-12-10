import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

from .candidates import candidates
from .sources import SCORES, Unavailable, load_puzzle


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
    for guess, origin in guesses:
        for n, answer, points in index.get(guess.casefold(), ()):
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
                            points=-rank[0], candidateSource=origin))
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


def main():
    parser = argparse.ArgumentParser(description="Solve and verify a dated Krillion Daily Dive.")
    parser.add_argument("--date", type=date.fromisoformat, help="Replay a released YYYY-MM-DD")
    parser.add_argument("--output", type=Path, default=Path("public/solutions"))
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    args = parser.parse_args()
    today = puzzle_day(datetime.now(timezone.utc))
    if args.date and args.date > today:
        parser.error("Choose a puzzle that has already opened in New York")
    day = (args.date or today).isoformat()
    if already_saved(args.output / f"{day}.json", day):
        return
    prompts, tables, sources = load_puzzle(day)
    rounds = solve(prompts, tables, candidates(day, args.cache))
    record = dict(date=day, rounds=rounds, total=sum(r["points"] for r in rounds),
                  sources=sources, verifiedAt=datetime.now(timezone.utc).isoformat())
    publish(record, args.output)
    print(f"Verified {day}: seven rounds, {record['total']}/700")


if __name__ == "__main__":
    try:
        main()
    except (Unavailable, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"Krillion8: {error}")
