"""Generate guesses without reading the target day's answers or player guesses."""

import gzip
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .sources import Unavailable, download

WIKI = "https://dumps.wikimedia.org/enwiki/latest/enwiki-latest-all-titles-in-ns0.gz"
HISTORY = "https://raw.githubusercontent.com/StruggleYang/krillion-dataset/3fa6753c9b47422eac84aef805f1f78d161f9851/data/krillion_dives.json"
COUNTRIES = "https://raw.githubusercontent.com/mledoze/countries/5d15c0ff8c87ef2f1f8e944093522d4b2de2dd5b/countries.json"


def cached(url, path):
    if path.is_file():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        pending = Path(temp.name)
    try:
        download(url, pending)
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)
    return path


def candidates(day, cache):
    history = json.loads(cached(HISTORY, cache / "history.json").read_bytes())
    for dive in history:
        if dive["date"] < day:
            for prompt in dive["prompts"]:
                for tier in prompt["tiers"]:
                    for pick in tier["picks"]:
                        yield pick, "prior dives"

    countries = json.loads(cached(COUNTRIES, cache / "countries.json").read_bytes())
    names = {c["cca3"]: c["name"]["common"] for c in countries}
    for country in countries:
        for neighbor in country["borders"]:
            yield f"{country['name']['common']} and {names[neighbor]}", "country borders"

    path = cached(WIKI, cache / "enwiki-titles.gz")
    try:
        with gzip.open(path, "rt", encoding="utf-8") as titles:
            if next(titles, "").strip() != "page_title":
                raise Unavailable("Unexpected Wikipedia title dump format")
            for line in titles:
                title = line.rstrip("\n").replace("_", " ")
                yield title, "Wikipedia"
                if title.endswith(")") and " (" in title:
                    yield title.rsplit(" (", 1)[0], "Wikipedia"
    except (EOFError, gzip.BadGzipFile, UnicodeError, Unavailable) as error:
        path.unlink(missing_ok=True)
        raise Unavailable("Invalid Wikipedia dump; retry to download a fresh copy") from error
