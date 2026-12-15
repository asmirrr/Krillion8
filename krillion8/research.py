"""Budgeted, read-only research over public prompts and factual entity names."""

import argparse
import csv
import gzip
import hashlib
import json
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from .candidates import candidates
from .learning import NY, POOL_LIMIT, STATE, category, key, performance, read, records, save, stamp
from .sources import AGENT, MANIFEST, Unavailable, archive_prompts, load_puzzle

WIKI = "https://en.wikipedia.org/w/api.php"
WD = "https://www.wikidata.org/w/api.php"
GBIF = "https://api.gbif.org/v1/species/search"
BOOKS = "https://openlibrary.org/search.json"
LEXICON = "https://dumps.wikimedia.org/enwiktionary/latest/enwiktionary-latest-all-titles-in-ns0.gz"
JOBS = "https://www.onetcenter.org/dl_files/database/db_31_0_csv/job_titles.csv"
WORDNET = "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/wordnet.zip"
WORDNET_SHA = "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59"
MAX_QUERIES = 12
MAX_REQUESTS = 52
MAX_NEW = 250
STOP = set("name a an the that has have of or with in on at for and who where you your its by to is are can "
           "one some type something people get it from like any which their whose than over under".split())


class Budget:
    def __init__(self):
        self.requests = 0
        self.deadline = time.monotonic() + 240
        self.last = 0
        self.blocked = set()

    def get(self, url, limit=4_000_000):
        host = url.split("/")[2]
        if host in self.blocked:
            raise Unavailable(f"{host} rate limited")
        for attempt in range(2):
            if self.requests >= MAX_REQUESTS or time.monotonic() + 12 >= self.deadline:
                raise Unavailable("Daily research request/time budget reached")
            time.sleep(max(0, 1.1 - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            self.requests += 1
            try:
                with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=10) as response:
                    data = response.read(limit + 1)
                if len(data) > limit:
                    raise Unavailable("Research response exceeds size limit")
                return data
            except HTTPError as error:
                error.close()
                if error.code == 429:
                    self.blocked.add(host)
                if error.code < 500 or attempt:
                    raise
            except (TimeoutError, OSError):
                if attempt:
                    raise

    def api(self, url, **params):
        result = json.loads(self.get(url + "?" + urlencode(params)))
        if "error" in result:
            raise Unavailable("Public source returned an API error")
        return result


def terms(prompt):
    words = re.findall(r"[^\W_]+", prompt.lower().split("(")[0], re.UNICODE)
    return " ".join(w for w in words if w not in STOP)[:110].strip()


def plan(current, history, past, day):
    summary = performance(history)
    weakness = summary["categories"]
    def gap(prompt):
        return weakness.get(category(prompt), {}).get("gapPerRound", 0)
    weak = [r for d in reversed(history[-30:]) for r in d["rounds"] if r["points"] < r.get("ceiling", 100)]
    weak.sort(key=lambda r: r.get("ceiling", 100)-r["points"], reverse=True)
    ordered = sorted(current, key=gap, reverse=True)
    prompts = list(dict.fromkeys(ordered + [r["prompt"] for r in weak]))
    options = []
    for prompt in prompts:
        topic, phrase = category(prompt), terms(prompt)
        if not phrase:
            continue
        words = phrase.split()
        generic = {"word", "double", "played", "way", "real", "fictional", "spoken", "designed", "physically"}
        focus = next((w for w in words if len(w) >= 3 and w not in generic), words[-1])
        queries = [("Wikipedia", "list of " + phrase), ("Wikidata", focus)]
        if topic == "occupations":
            context = " ".join(w for w in words if w not in ("job", "occupation", "profession", "career"))
            queries = [("Wikipedia", f"occupations {context} workers"), ("Wikidata", context or "occupation")]
        elif "something" in prompt.lower() and len(words) <= 3:
            verb = focus.removesuffix("s")
            queries = [("Wikipedia", f"{verb} mechanism"), ("Wikipedia", f"{verb} animal anatomy"),
                       ("Wikidata", verb)]
        if topic == "nature":
            queries.insert(0, ("GBIF", focus))
        if re.search(r"book|novel|author|literature", phrase):
            queries.insert(0, ("Open Library", phrase))
        queries.append(("Wikipedia", phrase))
        # Keep the topical primary query; promote a useful supplementary source
        # when it has actually added points on earlier published dives.
        queries[1:] = sorted(queries[1:], key=lambda q: -summary["sources"].get(
            "research/" + q[0], {}).get("extraPoints", 0))
        options.append([(src, q, prompt) for src, q in queries])
    # One primary search per prompt before allocating the remaining budget.
    cutoff = (date.fromisoformat(day) - timedelta(days=28)).isoformat()
    seen = {(p["source"], p["query"]) for p in past if p["date"] >= cutoff and p["ok"]}
    result = []
    # Reserve room for additional providers even in a large backlog.
    options = options[:max(8, len(current))]
    for col in range(4):
        for choices in options:
            if col >= len(choices):
                continue
            source, q, prompt = choices[col]
            if (source, q) not in seen:
                result.append((source, q, prompt))
                seen.add((source, q))
            if len(result) == MAX_QUERIES:
                return result
    return result


class Names(HTMLParser):
    """Extract display names from list/table cells and article links, including aliases."""
    def __init__(self):
        super().__init__()
        self.captures = []
        self.names = []

    def handle_starttag(self, tag, attrs):
        if tag in ("th", "td", "b", "i") or (tag == "a" and dict(attrs).get("href", "").startswith(("/wiki/", "./"))):
            self.captures.append((tag, []))

    def handle_data(self, data):
        for _, text in self.captures:
            text.append(data)

    def handle_endtag(self, tag):
        for i in range(len(self.captures)-1, -1, -1):
            label, text = self.captures[i]
            if label == tag:
                self.names.append("".join(text))
                del self.captures[i:]
                break


def search(source, query, net, pages):
    if source == "Wikipedia":
        hits = net.api(WIKI, action="query", list="search", srsearch=query, srlimit=3, format="json")
        for hit in hits["query"]["search"]:
            page = int(hit["pageid"])
            if page in pages:
                continue
            data = net.api(WIKI, action="parse", pageid=page, prop="text", formatversion=2, format="json")
            names = Names()
            names.feed(data["parse"]["text"])
            pages.add(page)
            for name in [hit["title"], *names.names[:1800]]:
                yield name, f"https://en.wikipedia.org/?curid={page}"
            break
    elif source == "GBIF":
        for row in net.api(GBIF, q=query, limit=30)["results"]:
            for name in [row.get("canonicalName"), *(v.get("vernacularName") for v in row.get("vernacularNames", [])
                                                     if v.get("language") in ("eng", "en"))]:
                yield name, f"https://www.gbif.org/species/{int(row['key'])}"
    elif source == "Wikidata":
        for row in net.api(WD, action="wbsearchentities", search=query, language="en", limit=20, format="json")["search"]:
            if re.fullmatch(r"Q\d+", row["id"]):
                for name in [row.get("label"), *row.get("aliases", [])]:
                    yield name, "https://www.wikidata.org/wiki/" + row["id"]
    elif source == "Open Library":
        for row in net.api(BOOKS, q=query, fields="key,title,author_name", limit=15)["docs"]:
            if re.fullmatch(r"/works/OL\d+W", row.get("key", "")):
                for name in [row.get("title"), *row.get("author_name", [])]:
                    yield name, "https://openlibrary.org" + row["key"]


def clean(raw):
    if not isinstance(raw, str):
        return ""
    name = " ".join(re.sub(r"\[\d+\]", "", raw).split()).strip(" ‘’\"")
    if not (2 <= len(name) <= 80 and len(name.split()) <= 9 and any(c.isalpha() for c in name)):
        return ""
    if any(c in name for c in "<>{}|=/") or name.lower().startswith(("http", "edit ", "list of ")):
        return ""
    if re.match(r"^(?:\d+(?:\.\d+)*\s|\(|\W+$)", name) or name.endswith((".", ",")):
        return ""
    if name.casefold() in {"unreliable source", "citation needed", "present location", "external links", "see also"}:
        return ""
    return name


def catalogue_names(source, cache, net, day):
    """Stream external names; this generator never receives the verifier."""
    import os
    from tempfile import NamedTemporaryFile
    is_dictionary = source == "Wiktionary"
    url = LEXICON if is_dictionary else JOBS
    path = cache / (f"wiktionary-{day[:7]}.gz" if is_dictionary else "onet-31.csv")
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        data = net.get(url, limit=48_000_000 if is_dictionary else 6_000_000)
        with NamedTemporaryFile(dir=cache, delete=False) as f:
            f.write(data)
        os.replace(f.name, path)
    if is_dictionary:
        try:
            with gzip.open(path, "rt", encoding="utf-8") as lines:
                if next(lines, "").strip() != "page_title":
                    raise ValueError("Unexpected Wiktionary header")
                for line in lines:
                    yield line.rstrip("\n").replace("_", " "), url
        except (OSError, EOFError, UnicodeError, ValueError):
            path.unlink(missing_ok=True)
            raise
    else:
        modifiers, roles = Counter(), Counter()
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                words = row["Job Title"].casefold().split()
                if len(words) == 2 and all(word.isalpha() for word in words):
                    modifiers[words[0]] += 1
                    roles[words[1]] += 1
                for field in ("Job Title", "Short Title", "Title"):
                    if row[field]:
                        yield row[field], url
        if source == "O*NET combinations":
            endings = [role for role, uses in roles.most_common(750) if uses >= 4]
            for prefix, count in modifiers.most_common(1800):
                if count >= 4:
                    for role in endings:
                        yield f"{prefix} {role}", url


def biological_terms(cache, net):
    path = cache / "wordnet.zip"
    data = path.read_bytes() if path.exists() else net.get(WORDNET, limit=12_000_000)
    if hashlib.sha256(data).hexdigest() != WORDNET_SHA:
        path.unlink(missing_ok=True)
        raise Unavailable("WordNet checksum mismatch")
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    animals, body = set(), set()
    with ZipFile(path) as archive, archive.open("wordnet/data.noun") as lines:
        for line in lines:
            # WordNet lexicographer files 05 and 08 describe animals and anatomy.
            if line[9:11] not in (b"05", b"08") or not line[:8].isdigit():
                continue
            cols = line.decode("ascii").split()
            group = animals if cols[1] == "05" else body
            group.update(w for w in cols[4:4+2*int(cols[3], 16):2] if w.isalpha() and w.islower())
    return animals, body | {w + "s" for w in body}


def grade_catalogues(tables, prompts, pool, pending, cache, net, day, started, errors):
    index = {}
    for i, table in enumerate(tables):
        for answer, points in table.items():
            index.setdefault(answer.casefold(), []).append((i, points))
    sources = ["Wiktionary"]
    if any(category(q) == "occupations" for q in prompts):
        sources.extend(["O*NET", "O*NET combinations"])
    # Join the two vocabularies on the verifier index instead of materializing
    # billions of pairs. Both components must be independently attested.
    prefixes = {}
    if any(category(q) in ("health", "nature") or "something" in q.lower() for q in prompts):
        try:
            animals, parts = biological_terms(cache, net)
            for text in index:
                noun, _, part = text.rpartition(" ")
                if part in parts and noun.split(" ")[-1] in animals:
                    prefixes.setdefault(noun, []).append(part)
        except (OSError, ValueError, BadZipFile, Unavailable) as exc:
            errors.append(f"WordNet: {str(exc)[:140]}")
    for source in sources:
        try:
            for name, url in catalogue_names(source, cache, net, day):
                folded = name.casefold()
                if source == "Wiktionary" and folded in prefixes:
                    for part in prefixes[folded]:
                        phrase = f"{name} {part}"
                        i, _ = max(index[phrase.casefold()], key=lambda m: m[1])
                        k = key(phrase)
                        if k not in pool and k not in pending and clean(phrase) == phrase:
                            pending[k] = dict(name=phrase, source="WordNet + Wiktionary", url=WORDNET,
                                              vocabulary=url, query=terms(prompts[i]), topic=category(prompts[i]),
                                              firstSeen=started)
                matches = index.get(folded)
                if matches and clean(name) == name:
                    k = key(name)
                    if k not in pool and k not in pending:
                        i, _ = max(matches, key=lambda entry: entry[1])
                        pending[k] = dict(name=name, source=source, url=url, query=terms(prompts[i]),
                                          topic=category(prompts[i]), firstSeen=started)
        except (OSError, EOFError, KeyError, ValueError, Unavailable) as exc:
            errors.append(f"{source}: {str(exc)[:140]}")


def run(day, directory, cache):
    db = directory / "research.json"
    ledger = read(db, {"queries": [], "runs": [], "pages": []})
    if any(r["date"] == day and r["status"] == "ok" for r in ledger["runs"]):
        print(f"Research already completed for {day}")
        return
    poolpath = directory / "candidates.json"
    pool = {key(r["name"]): r for r in read(poolpath, []) if "grade" in r or clean(r["name"])}
    net = Budget()
    history = [r for r in records() if r["date"] <= day]
    recent = [r for r in history if r["date"] < day]
    started = stamp()
    stats = Counter(queries=0, new=0, duplicates=0, baselineDuplicates=0, verified=0)
    errors = []
    pending = {}
    pages = set(ledger["pages"][-400:])
    new_pages = set(pages)
    try:
        manifest = json.loads(net.get(f"{MANIFEST}/{day}/meta.json"))
        if manifest["game_id"] != day or manifest["mode"] != "daily" or [r["round"] for r in manifest["prompts"]] != list(range(1, 8)):
            raise Unavailable("Incomplete daily research prompts")
        current = [r["prompt"] for r in manifest["prompts"]]
    except (OSError, ValueError, KeyError, TypeError, Unavailable) as exc:
        errors.append(f"Prompt retrieval: {str(exc)[:140]}")
        try:
            _, titles, _ = archive_prompts(day, net.get)
            current = [t for _, t in titles]
        except (OSError, Unavailable, ValueError) as fallback:
            errors.append(f"Archive: {str(fallback)[:140]}")
            current = []
    tasks = plan(current, recent, ledger["queries"], day)
    success = 0
    for source, query, prompt in tasks:
        before = len(pending)
        ok = True
        try:
            for raw, url in search(source, query, net, new_pages):
                name = clean(raw)
                if not name:
                    continue
                k = key(name)
                if k in pool or k in pending:
                    stats["duplicates"] += 1
                elif len(pending) < 6000:
                    pending[k] = dict(name=name, source=source, url=url, query=query,
                                      topic=category(prompt), firstSeen=started)
            success += 1
        except (OSError, ValueError, KeyError, TypeError, Unavailable) as exc:
            ok = False
            errors.append(f"{source}: {str(exc)[:140]}")
        stats["queries"] += 1
        ledger["queries"].append(dict(date=day, source=source, query=query, prompt=prompt,
                                      extracted=len(pending)-before, ok=ok))
    evaluation_day = day if current else (recent[-1]["date"] if recent else None)
    evaluated = False
    replay = []
    # One previously missed round per run, with a cooldown. Keep retrospective
    # improvements separate from points actually earned at publication time.
    reviewed = {(trial["date"], trial["round"]) for run in ledger["runs"][-28:]
                for trial in run.get("replays", [])}
    missed = [(d["date"], r) for d in reversed(recent[-30:]) for r in d["rounds"]
              if r["points"] < r.get("ceiling", 100) and (d["date"], r["round"]) not in reviewed]
    if missed and current:
        prior_day, previous = max(missed, key=lambda x: x[1].get("ceiling", 100)-x[1]["points"])
        try:
            questions, scores, _ = load_puzzle(prior_day, fetch=net.get)
            number = previous["round"]
            table = scores[number-1]
            if questions[number-1] != previous["prompt"] or table.get(previous["answer"]) != previous["points"]:
                raise Unavailable("Saved result no longer matches prior grading data")
            historical = (prior_day, previous, table)
        except (OSError, ValueError, KeyError, TypeError, Unavailable) as exc:
            errors.append(f"Optional replay: {str(exc)[:140]}")
            historical = None
    else:
        historical = None
    if evaluation_day:
        try:
            prompts, tables, _ = load_puzzle(evaluation_day, fetch=net.get)
            targets = [(evaluation_day, i) for i in range(1, 8)]
            if historical:
                prior_day, previous, table = historical
                prompts.append(previous["prompt"])
                tables.append(table)
                targets.append((prior_day, previous["round"]))
            grade_catalogues(tables, prompts, pool, pending, cache, net, day, started, errors)
            evaluated = True
            for (target_day, i), table in zip(targets, tables, strict=True):
                for answer, score in table.items():
                    k = key(answer)
                    row = pending.get(k) or pool.get(k)
                    if row and row["name"].casefold() == answer.casefold() and score > row.get("grade", {}).get("points", 0):
                        row["grade"] = dict(date=target_day, round=i, points=score)
        except (OSError, ValueError, KeyError, TypeError, Unavailable) as exc:
            errors.append(f"Optional grading: {str(exc)[:140]}")
    if pending:
        for name, _ in candidates(day, cache):
            if pending.pop(name.casefold(), None) is not None:
                stats["baselineDuplicates"] += 1
    # Give every round representation when a broad catalogue has thousands of ties.
    groups = {}
    for row in pending.values():
        grade = row.get("grade", {})
        groups.setdefault((grade.get("points", 0), grade.get("round", row["query"])), []).append(row)
    incoming = []
    exploration = min(40, sum(len(rows) for (s, _), rows in groups.items() if s == 0))
    for score in sorted({s for s, _ in groups}, reverse=True):
        limit = MAX_NEW - exploration if score else MAX_NEW
        buckets = [iter(rows) for (s, _), rows in groups.items() if s == score]
        while buckets and len(incoming) < limit:
            active = []
            for bucket in buckets:
                row = next(bucket, None)
                if row and len(incoming) < limit:
                    incoming.append(row)
                    active.append(bucket)
            buckets = active
    available = stamp()
    for row in incoming:
        row["firstSeen"] = available
        pool[key(row["name"])] = row
    retained = sorted(pool.values(), key=lambda r: (r.get("grade", {}).get("points", 0), r["firstSeen"]), reverse=True)[:POOL_LIMIT]
    if historical and evaluated:
        evidence = {r["name"].casefold(): r["source"] for r in retained}
        best = max((points for a, points in historical[2].items() if a.casefold() in evidence), default=0)
        replay.append(dict(date=prior_day, round=previous["round"], published=previous["points"],
                           withResearch=max(previous["points"], best), gain=max(0, best-previous["points"])))
    stats.update(new=len(incoming), verified=sum("grade" in r for r in incoming), requests=net.requests)
    by_source = Counter(r["source"] for r in incoming)
    status = "ok" if success or evaluated or not tasks and (current or recent) else "failed"
    log = dict(date=day, startedAt=started, finishedAt=stamp(), status=status,
               gradedAgainst=evaluation_day if evaluated else None, additionsBySource=dict(by_source),
               replays=replay, **stats, errors=errors)
    ledger["runs"] = (ledger["runs"] + [log])[-90:]
    ledger["queries"] = ledger["queries"][-1100:]
    ledger["pages"] = (ledger["pages"] + sorted(new_pages - pages))[-400:]
    save(poolpath, sorted(retained, key=lambda r: key(r["name"])))
    save(db, ledger)
    print(json.dumps(log, ensure_ascii=True))
    if status == "failed":
        raise SystemExit("No research source succeeded")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", type=Path, default=STATE)
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    args = parser.parse_args()
    day = datetime.now(NY).date().isoformat()
    try:
        run(day, args.state, args.cache)
    except Exception as error:
        # Keep catastrophic input/cache failures visible even if the ledger itself is unreadable.
        from .learning import record_event
        record_event(args.state / "research-errors.json", day, "failed", error)
        raise
