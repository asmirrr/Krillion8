"""Persistent research data and date-aware measurements. All state lives outside public/."""

import json
import os
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

STATE = Path("state")
SOLUTIONS = Path("public/solutions")
NY = ZoneInfo("America/New_York")
POOL_LIMIT = 6000


def stamp():
    return datetime.now(timezone.utc).isoformat()


def read(path, default):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        return default


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        pending = Path(stream.name)
    try:
        pending.write_text(payload, encoding="utf-8")
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def key(name):
    return " ".join(unicodedata.normalize("NFC", name).casefold().split())


def record_event(path, day, event, detail=""):
    if path is None:
        return
    try:
        events = read(path, [])
        events.append(dict(time=stamp(), date=day, event=event, detail=str(detail)[:300]))
        save(path, events[-90:])
    except (ValueError, AttributeError, OSError) as error:
        print(f"Could not append {event} to {path}: {error}")


def eligible(path, day, cutoff=None):
    # Validate the optional data as a unit before yielding anything to the solver.
    try:
        pool = read(path, [])
        if not isinstance(pool, list) or len(pool) > POOL_LIMIT:
            raise ValueError("invalid candidate pool")
        accepted = []
        for row in pool:
            when = datetime.fromisoformat(row["firstSeen"])
            name, source = row["name"], row["source"]
            if not (when.tzinfo and isinstance(name, str) and 0 < len(name) <= 100
                    and isinstance(source, str) and 0 < len(source) <= 32):
                raise ValueError("invalid candidate metadata")
            if when.astimezone(NY).date().isoformat() <= day and (cutoff is None or when <= cutoff):
                accepted.append((name, "research/" + source))
        return accepted
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"Research pool unavailable; using baseline candidates ({type(error).__name__})")
        return []


def remember_dive(path, record, tables):
    """Learn from the completed round only after its verified result is saved."""
    lessons = read(path, {})
    day = record["date"]
    if day in lessons:
        return
    entries = []
    for row, table in zip(record["rounds"], tables, strict=True):
        n = row["round"]
        selected = [row["answer"]]
        if row["points"] < row["ceiling"]:
            selected.extend(sorted(a for a, s in table.items() if s == row["ceiling"])[:3])
        for answer in selected:
            entries.append(dict(name=answer, points=table[answer], round=n,
                                source=record["sources"]["grading"] + f"p{n}.json"))
    lessons[day] = dict(learnedAt=stamp(), entries=entries)
    save(path, {d: lessons[d] for d in sorted(lessons)[-180:]})


def prior_lessons(path, day, cutoff=None):
    try:
        names = set()
        for d, lesson in read(path, {}).items():
            acquired = datetime.fromisoformat(lesson["learnedAt"])
            if d < day and acquired.astimezone(NY).date().isoformat() <= day and (not cutoff or acquired <= cutoff):
                names.update(row["name"] for row in lesson["entries"] if isinstance(row["name"], str))
        return [(name, "research/completed dives") for name in sorted(names)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print("Historical learning unavailable; continuing without it")
        return []


TOPICS = {
    "occupations": r"\b(job|jobs|profession|occupation|career|trade|worker)\b",
    "geography": r"countr(?:y|ies)|border|coast|geograph|city|cities|capital|island|landmark|river",
    "nature": r"animal|species|plant|pepper|fruit|vegetable|bird|fish|flower|tree|insect",
    "health": r"medical|body|bone|dentist|surgery|cosmetic|procedure|disease",
    "culture": r"film|movie|actor|music|band|song|television|tv |channel|artist|author|book|novel",
    "sports": r"sport|athlete|championship|team|world cup|league|olympic",
    "organizations": r"brand|company|organization|organisation|manufacturer|business|law",
    "history": r"histor|century|ancient|war |dynasty|president|monarch",
}


def category(prompt):
    return next((name for name, pattern in TOPICS.items() if re.search(pattern, prompt, re.I)), "other")


def performance(records):
    days, sources = [], defaultdict(Counter)
    categories = defaultdict(Counter)
    for record in sorted(records, key=lambda r: r["date"]):
        baseline = 0
        for row in record["rounds"]:
            points = row["points"]
            original = row.get("baselinePoints", points)
            baseline += original
            topic = categories[category(row["prompt"])]
            topic.update(rounds=1, missingPoints=row.get("ceiling", 100) - points)
            src = sources[row["candidateSource"]]
            src.update(wins=1, awardedPoints=points, extraPoints=points - original)
        days.append(dict(date=record["date"], score=record["total"], baseline=baseline,
                         gain=record["total"] - baseline, verified=len(record["rounds"])))
    for group in categories.values():
        group["gapPerRound"] = round(group["missingPoints"] / group["rounds"], 2)
    return dict(days=days, average=round(sum(d["score"] for d in days)/len(days), 2) if days else None,
                sources=dict(sources), categories=dict(categories),
                totalGain=sum(d["gain"] for d in days))


def records(directory=SOLUTIONS):
    from .__main__ import valid_record
    result = []
    for path in sorted(directory.glob("????-??-??.json")):
        record = read(path, None)
        if not valid_record(record, path.stem):
            raise ValueError(f"Invalid archived result: {path}")
        result.append(record)
    return result


if __name__ == "__main__":
    archive = records()
    summary = performance(archive)
    events = read(STATE / "solver-events.json", [])
    try:
        research = read(STATE / "research.json", {}).get("runs", [])
    except (OSError, AttributeError, ValueError):
        research = []
    def latest(values):
        return max((v for v in values if v), default=None)
    summary["lastRetrieval"] = latest([r.get("retrievedAt") for r in archive]
                                      + [e["time"] for e in events if e["event"] == "retrieved"])
    summary["lastSolve"] = latest([r.get("verifiedAt") for r in archive])
    summary["lastResearch"] = research[-1] if research else None
    save(STATE / "performance.json", summary)
    print(f"{len(summary['days'])} dives, mean {summary['average']}/700; "
          f"{summary['totalGain']} incremental points from research.")
