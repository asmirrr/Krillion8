"""Retrospective source comparison on the pinned, sampled KrillionHQ archive."""

from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import re

from krillion8.candidates import HISTORY, cached, candidates
from krillion8.learning import NY
from krillion8.research import Budget, catalogue_names, clean

POINTS = {"Plankton": 10, "Too clever": 15, "Schooler": 30, "Rare": 60,
          "Deep cut": 85, "One in a Krillion": 100}


def main():
    cache = Path(".cache")
    data = json.loads(cached(HISTORY, cache / "history.json").read_bytes())
    wanted = {a.casefold() for d in data for p in d["prompts"] for t in p["tiers"] for a in t["picks"]}
    # Hold historical trivia aside and introduce it only after grading each date.
    baseline = {a.casefold() for a, _ in candidates("0001-01-01", cache) if a.casefold() in wanted}
    extra = {}
    for source in ("Wiktionary", "O*NET"):
        extra[source] = {a.casefold() for a, _ in catalogue_names(source, cache, Budget(),
                          datetime.now(NY).date().isoformat()) if a.casefold() in wanted and clean(a) == a}
    counts = Counter()
    improved = []
    for dive in sorted(data, key=lambda d: d["date"]):
        finished = set()
        for n, prompt in enumerate(dive["prompts"], 1):
            grades = {a.casefold(): POINTS[t["name"]] for t in prompt["tiers"] for a in t["picks"]}
            if not grades:
                continue
            original = max((v for k, v in grades.items() if k in baseline), default=0)
            occupations = re.search(r"\b(job|profession|occupation|career)\b", prompt["q"], re.I)
            enriched = max((v for k, v in grades.items() if k in extra["Wiktionary"] or
                            (occupations and k in extra["O*NET"])), default=0)
            final = max(original, enriched)
            counts.update(rounds=1, baseline=original, augmented=final)
            if final > original:
                improved.append((dive["date"], n, original, final))
            finished.update(grades)
        baseline.update(finished)
    print(json.dumps(dict(dives=len(data), **counts, extraPoints=counts["augmented"]-counts["baseline"],
                          improvedRounds=len(improved), improvements=improved), indent=2))


if __name__ == "__main__":
    main()
