# Krillion8

[Open Krillion8](https://krillion8.vercel.app) and press **Uncover** to see one verified answer, its points and its prompt for each of today’s seven Krillion rounds, in game order.

## How the solver works

The Daily Dive resets at midnight in New York. Many answers can be correct, and the game assigns rarity tiers; seven top-tier answers score 700. The publisher sometimes picks the top answer for its story too. [Official game](https://krillion.io/) · [Scoring FAQ](https://krillion.io/faq) · [Daily reset](https://krillionanswers.com/archive/)

1. Check the date, seven round numbers and ordered prompts against the grading archive. If Microhx is late, use KrillionAnswers' dated archive. When wording differs, require the prompt slug to match the grading heading with the same date, position and question. Any unexplained difference blocks publication. [Manifest](https://github.com/Microhx/krillion-answers/tree/main/data/daily) · [Independent archive](https://krillionanswers.com/archive/) · [Grading archive](https://krillion.vip/krillion-archives/)
2. Stream English Wikipedia titles and redirects, including titles without parenthetical disambiguators. Also enumerate country pairs from actual borders and names from strictly earlier dives in a pinned historical corpus. The generator never sees the target day’s scoring tables.
3. Match candidates to round-specific accepted spellings by case-insensitive equality. Keep the best match per round, with ties broken by shorter spelling then lexical order. The verifier checks each round’s accepted-answer count and rechecks the chosen spelling and points.
4. Publish only when all seven rounds pass. Store prompts, answers, scores, origins, source URLs and a verification timestamp in `public/solutions/YYYY-MM-DD.json`. Files are created atomically and never overwritten.

The solver uses public mirror grades and never submits a game or leaderboard entry. Its score is the best found in its candidate pool; new phrases absent from the pool can cost points. Zero matches, mirror disagreement or an unavailable source blocks publication for that date.

### Candidate data and credits

- English Wikipedia supplies the main title index (about 110 MB compressed, cached monthly; delete `.cache/enwiki-titles.gz` to refresh). [Dumps](https://dumps.wikimedia.org/enwiki/latest/)
- Country borders and names come from mledoze/countries under ODbL. [Dataset](https://github.com/mledoze/countries)
- Historical spellings come from KrillionHQ’s Daily Dive Dataset, CC BY 4.0. [StruggleYang/krillion-dataset](https://github.com/StruggleYang/krillion-dataset)
- Prompt metadata comes from Microhx; popularity estimates are excluded. Krillion.vip supplies tier tables. Krillion belongs to its publisher. [Microhx notice](https://github.com/Microhx/krillion-answers/blob/main/DATA-NOTICE.md) · [Krillion.vip](https://krillion.vip/krillion-archives/)

## Run locally

Use Python 3.11 or newer from the repository root. Linux uses its system time-zone database; Windows installs IANA zones from `requirements.txt`.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m krillion8
python -m http.server 8000 --bind 127.0.0.1 --directory public
```

Open [the local site](http://127.0.0.1:8000); it always requests the current New York date. For a historical replay, pass the date and a fresh output directory. Add `--backfill 7` (up to 30) to check earlier dates and fill missing records, stopping at the latest archived solution before the target. Older-date failures exit nonzero without discarding a verified target date.

```sh
python -m krillion8 --date 2026-12-08 --output .cache/replay-check
python -m krillion8 --date 2026-12-20 --backfill 7 --output .cache/replay-check
```

## Daily automation

The **Daily Krillion** Action schedules UTC attempts at **4:43 and 5:43** and **16:43 and 17:43**, near **12:43 a.m.** and **12:43 p.m. America/New_York** in standard and daylight time. It does not filter on the runner clock because GitHub may start jobs late. A verified date exits before fetching. A separate backfill step checks up to thirty recent dates back to the latest archived solution, logs failures in `state/solver-events.json`, and fails the workflow if a gap remains while still publishing passing dates. The target retries after 2, 10, 20 and 30 minutes; persistent disagreements stay unpublished. Manual runs accept an optional date and backfill range.

Enable Actions on `main` with `contents: write` and pushes allowed. The workflow uses GitHub’s token and runs from **Actions → Daily Krillion → Run workflow** or on solver changes to `main`. Runs are serialized. Re-running a solved day fills recent gaps and exits without a commit when nothing changed. [Scheduling docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Vercel deployment

Import the public repo as a Vercel project, choose **Other**, and use the repo root. `vercel.json` serves `public/` with no install or build step. With the CLI, run `vercel link` and `vercel --prod` from the root. [Vercel Git setup](https://vercel.com/docs/git)

The browser fetches only the current dated JSON, and only after **Uncover**. A Vercel rewrite reads new solution files from GitHub without a frontend redeploy; the raw-file CDN may lag several minutes. Forks must update the rewrite’s repo and branch. No Vercel secret, database or paid API is needed by the daily job.

## Autonomous research and analysis

Schedules target New York times with paired UTC cron entries, so daylight saving time needs no runner-hour gate. Research and analysis run independently of the solver on standard Linux runners, with no external accounts, API keys, model, paid search or database. GitHub’s short-lived token commits explicit data paths. Research data stays outside `public/`.

| Process | Schedule | Persistent output |
| --- | --- | --- |
| Daily research | 12:23 a.m. (paired UTC attempts) | `state/candidates.json`, `state/research.json` and an error log on failure |
| Daily solver | 12:43 a.m. and 12:43 p.m. (paired UTC attempts; backfills up to 30 recent days) | Dated solutions and `state/solver-events.json` |
| Performance analysis | After solver runs and at 4:27 a.m. (paired UTC attempts) | `state/performance.json` |

Research reads the seven current prompts when available and up to 30 prior dives for weaknesses. It ranks categories by points missed, generates keyword and list queries, covers current rounds first, and favors providers with proven score gains. Successful queries cool down for 28 days; the last 400 Wikipedia page IDs suppress redundant article fetches.

Candidate spellings come from Wikipedia list/table names, Wikidata labels and aliases, GBIF species names, Open Library titles and authors, a monthly Wiktionary index, and O*NET 31.0 job titles for occupational prompts. The grader uses exact case-insensitive matching. Earlier grades affect retention only. [Wikimedia](https://dumps.wikimedia.org/enwiktionary/latest/) · [Wikidata](https://www.wikidata.org/wiki/Wikidata:Data_access) · [GBIF](https://techdocs.gbif.org/en/openapi/) · [Open Library](https://openlibrary.org/developers/api) · [O*NET 31.0, USDOL/ETA, CC BY 4.0](https://www.onetcenter.org/database.html)

The store deduplicates normalized names, filters baseline matches, and keeps spelling, source URL, query, topic and discovery time. Each run admits up to 250 discoveries, reserving up to 40 for exploration. Verified discoveries win ties; highest grade then recency governs retention up to 6,000 names. Caches are disposable.

The occupation generator combines modifiers and roles appearing at least four times in two-word job titles. For anatomy and broad physical prompts, it joins Wiktionary animal names with Princeton WordNet 3.0 body-part terms and requires the full phrase to pass the grader. One earlier missed round per run is revisited with a 28-run cooldown; gains appear only under `replays`. `state/lessons.json` keeps selected names and up to three better alternatives per missed round for later dives, retaining 180 dives. [WordNet license](https://wordnet.princeton.edu/license-and-commercial-use) · [NLTK mirror](https://github.com/nltk/nltk_data/blob/gh-pages/packages/corpora/wordnet.zip)

Live research allows 12 queries and 52 HTTP attempts, spaces requests by at least 1.1 seconds, stops contacting rate-limited hosts, and has a 4-minute network window and 12-minute job timeout. Responses cap at 4 MB; optional catalogues at 6–48 MB. Snapshots keep 90 runs, 1,100 queries and 90 solver events.

Each solution records the round’s best baseline score, chosen score, source and ceiling. Baseline misses count as zero; the difference measures research gain. `state/performance.json` lists scores, mean, source wins, extra points and category gaps; `state/research.json` logs queries, duplicates, discoveries, verifications and errors. Actions logs runner, test and publication failures.

Same-day discoveries count only if committed before checkout. Missing or malformed pools fall back to the original search. Replays exclude future or late discoveries. Research and analysis never edit solver code or results. A 700 needs seven real 100-point matches.

For experiments, pass `--state .cache/trial` to research and solver and `--output .cache/trial-results` to the solver. To test live requests without changing data, choose **Daily research → Run workflow → validate**.

```sh
python -m krillion8.research
python -m krillion8
python -m krillion8.learning
python -m unittest discover -s tests -v
```

Paired UTC schedules avoid local cron fields. Delayed or duplicate runs are safe: completed dates and research passes exit early, and analysis commits only on change. Backfill repairs recent gaps up to 30 days. GitHub may still delay or drop schedules.
