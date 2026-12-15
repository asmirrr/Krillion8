"""Read the published round manifest and the separately hosted scoring tables."""

import json
import re
import shutil
import time
import unicodedata
from html.parser import HTMLParser
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from http.client import HTTPException

AGENT = "Krillion8/1.0 (+https://github.com/asmirrr/Krillion8)"
MANIFEST = "https://raw.githubusercontent.com/Microhx/krillion-answers/main/data/daily"
SCORES = {"krillion": 100, "deepcut": 85, "rare": 60, "schooler": 30,
          "tooclever": 15, "plankton": 10}


class Unavailable(Exception):
    """The inputs do not support publishing a verified daily result."""


def download(url, output=None):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=45) as response:
                if output is None:
                    return response.read()
                with output.open("wb") as dest:
                    shutil.copyfileobj(response, dest)
                return
        except (OSError, URLError, HTTPException) as error:
            retryable = not isinstance(error, HTTPError) or error.code in (408, 429) or error.code >= 500
            if not retryable or attempt == 2:
                raise Unavailable(f"Download failed for {url}: {error}") from error
            time.sleep(2 ** attempt)


def read_json(url):
    try:
        return json.loads(download(url))
    except (ValueError, UnicodeError) as error:
        raise Unavailable(f"Invalid JSON at {url}") from error


class RoundHeadings(HTMLParser):
    def __init__(self):
        super().__init__()
        self.headings = []
        self.counts = []
        self.in_round_header = False
        self.capture = None
        self.canonical = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs.get("href")
        if tag == "h3" and re.fullmatch(r"p[1-7]-title", attrs.get("id", "")):
            self.in_round_header = True
            self.capture = []
            self.headings.append((int(attrs["id"][1]), self.capture))
        if tag == "p" and self.in_round_header:
            self.capture = []
            self.counts.append(self.capture)

    def handle_data(self, data):
        if self.capture is not None:
            self.capture.append(data)

    def handle_endtag(self, tag):
        if tag in ("h3", "p"):
            self.capture = None
        if tag == "header":
            self.in_round_header = False


def prompt_slug(text):
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub("[^a-z0-9]+", "-", text.lower()).strip("-")


def archive_prompts(day, get):
    url = f"https://krillionanswers.com/archive/{day}/"
    archive = get(url).decode("utf-8")
    meta = RoundHeadings()
    meta.feed(archive)
    if meta.canonical == "https://krillionanswers.com/today/":
        pattern = rf'<h2><a href="/today/{day}/([1-7])/">([^<>]+)</a></h2>'
        titles = [(int(i), unescape(t)) for i, t in re.findall(pattern, archive)]
    elif meta.canonical == url:
        titles = list(enumerate([unescape(t) for t in re.findall(r"<h2>([^<>]+)</h2>", archive)], 1))
    else:
        titles = []
    if [n for n, _ in titles] != list(range(1, 8)):
        raise Unavailable(f"No independent seven-prompt manifest for {day}")
    # A displayed question can be reworded while the archive's original slug
    # remains unchanged. Bind both forms to the dated ID and round position.
    slugs = {}
    for n, title in titles:
        pattern = (rf'"id":"daily:{day}:p{n}",(?:"officialPromptId":"p{n}",)?'
                   rf'"position":{n},"question":("(?:[^"\\]|\\.)*"),"slug":"([a-z0-9-]+)"')
        matches = re.findall(pattern, archive.replace('\\"', '"'))
        if len(matches) == 1 and json.loads(matches[0][0]) == title:
            slugs[n] = matches[0][1]
    return url, titles, slugs


def load_puzzle(day, *, fetch=None):
    get = fetch or download
    get_json = read_json if fetch is None else lambda url: json.loads(fetch(url))
    manifest_url = f"{MANIFEST}/{day}/meta.json"
    base = f"https://krillion.vip/today/krillion-{day}-question/"
    archive = None
    try:
        manifest = get_json(manifest_url)
    except (Unavailable, HTTPError):
        # Some manifests arrive late. Accept a second independent archive only
        # when its canonical date and all seven headings match the scoring site.
        archive = archive_prompts(day, get)
        manifest_url, titles, _ = archive
        manifest = dict(mode="daily", game_id=day, rounds=7,
                        prompts=[dict(round=i, prompt=t) for i, t in titles])
    if (manifest.get("mode"), manifest.get("game_id"), manifest.get("rounds")) != ("daily", day, 7):
        raise Unavailable(f"Manifest does not identify seven daily rounds for {day}")
    headings = RoundHeadings()
    headings.feed(get(base).decode("utf-8"))
    rounds = [(p["round"], p["prompt"]) for p in manifest["prompts"]]
    grading = [(n, "".join(t)) for n, t in headings.headings]
    if ([n for n, _ in rounds] != list(range(1, 8)) or
            any(not isinstance(q, str) or not q.strip() for _, q in rounds) or
            headings.canonical != base or len(headings.counts) != 7 or
            [n for n, _ in grading] != list(range(1, 8))):
        raise Unavailable(f"Dated sources disagree on the seven prompts for {day}")
    sources = {"prompts": manifest_url, "grading": base}
    if rounds != grading:
        url, titles, slugs = archive or archive_prompts(day, get)
        if titles != rounds or any(q != text and slugs.get(n) != prompt_slug(text)
                                   for (n, q), (_, text) in zip(rounds, grading)):
            raise Unavailable(f"Dated sources disagree on the seven prompts for {day}")
        sources["promptIdentity"] = url
    tables = []
    for n, _ in rounds:
        sheet = get_json(f"{base}p{n}.json")
        if not isinstance(sheet, dict) or not sheet or sheet.keys() - SCORES.keys():
            raise Unavailable(f"Unknown score table in round {n}")
        table = {}
        for tier, rows in sheet.items():
            if not isinstance(rows, list):
                raise Unavailable(f"Invalid tier in round {n}")
            for row in rows:
                answer = row["answer"]
                if not isinstance(answer, str) or not answer.strip():
                    raise Unavailable(f"Empty answer in round {n}")
                if answer in table and table[answer] != SCORES[tier]:
                    raise Unavailable(f"Conflicting scores in round {n}")
                table[answer] = SCORES[tier]
        count_label = "".join(headings.counts[n-1]).strip()
        expected = re.fullmatch(r"([\d,]+) accepted answers?", count_label)
        if not table or not expected or int(expected[1].replace(",", "")) != sum(map(len, sheet.values())):
            raise Unavailable(f"Incomplete scoring table in round {n}")
        tables.append(table)
    return [q for _, q in rounds], tables, sources
