# Krillion8

[Open Krillion8](https://krillion8.vercel.app) and press **Uncover** to see one verified answer for each of todayâ€™s seven Krillion prompts, in game order.

## How the solver works

The Daily Dive changes at midnight in New York. Players get 25 seconds per prompt. Many answers can be correct, and the game assigns their rarity tiers. Seven top-tier answers score 700 points. The publisher sometimes chooses the top answer for its story as well as its rarity. [Official game](https://krillion.io/) Â· [Official scoring FAQ](https://krillion.io/faq) Â· [Daily reset](https://krillionanswers.com/archive/)

1. Check the date, seven round numbers and ordered prompts against the grading archive. If Microhx is late, use KrillionAnswers' dated archive or its seven date-specific links. When wording differs, require the original prompt slug on the independent archive to match the grading heading, with the same date, position and displayed question. Any unexplained difference blocks publication. [Prompt manifest archive](https://github.com/Microhx/krillion-answers/tree/main/data/daily) Â· [Independent archive](https://krillionanswers.com/archive/) Â· [Grading archive](https://krillion.vip/krillion-archives/)
2. Generate candidates by streaming English Wikipedia titles and redirects, including titles with their parenthetical disambiguator removed. Also enumerate country pairs from actual border relationships and names found in strictly earlier dives in a pinned historical corpus. The generator has no access to the target dayâ€™s scoring tables.
3. Check each candidate against the round-specific accepted spellings using case-insensitive equality. Retain the highest-scoring match per round. Break ties by shorter spelling, then lexical order. The verifier checks the archiveâ€™s reported entry count for each round and rechecks the selected canonical spelling and points.
4. Publish only when all seven rounds pass. Store the prompts, canonical answers, scores, candidate origins, source URLs and verification timestamp in `public/solutions/YYYY-MM-DD.json`. Each dated file is created atomically and an existing file is preserved.

Verification uses the public mirrorâ€™s recorded grades. The solver does not submit a game or leaderboard entry. Its score is the best found in its independent candidate pool. A new phrase absent from that pool can cost points. A round with zero verified matches, a disagreement between mirrors, or an unavailable source prevents publication for the date.

### Candidate data and credits

- English Wikipedia contributors supply the main-namespace title index. The first run downloads approximately 110 MB compressed and streams it from disk. Actions caches the dump by month. Delete the local `.cache/enwiki-titles.gz` to refresh it. [Wikimedia dumps](https://dumps.wikimedia.org/enwiki/latest/)
- Country borders and common names come from mledoze/countries, distributed under ODbL. [Countries dataset and license](https://github.com/mledoze/countries)
- Historical candidate spellings come from KrillionHQâ€™s Daily Dive Dataset, CC BY 4.0. The solver extracts short candidate names from the pinned snapshot. [StruggleYang/krillion-dataset](https://github.com/StruggleYang/krillion-dataset)
- Daily prompt metadata comes from Microhx. Its estimated popularity scores are excluded. Krillion.vip supplies the separate tier tables. Krillion and its prompts belong to their publisher. [Microhx data notice](https://github.com/Microhx/krillion-answers/blob/main/DATA-NOTICE.md) Â· [Krillion.vip](https://krillion.vip/krillion-archives/)

## Run locally

Use Python 3.11 or newer and run these commands from the repository root. Linux uses its system time-zone database. On Windows the requirements file installs the IANA time zones.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m krillion8
python -m http.server 8000 --bind 127.0.0.1 --directory public
```

Open [the local website](http://127.0.0.1:8000). For a historical replay, supply the released date and a fresh output directory. The public page always requests the current New York date.

```sh
python -m krillion8 --date 2026-12-08 --output .cache/replay-check
```

## Daily automation

The **Daily Krillion** GitHub Action runs at **12:43 a.m. America/New_York**, with a **12:43 p.m.** recovery check for late mirrors. An already verified date exits before fetching anything. GitHub can delay schedules. Each job pins its target date and retries unavailable puzzles after 2, 10, 20 and 30 more minutes. A persistent disagreement leaves that date unpublished. The manual workflow accepts an optional released date for recovery.

Enable Actions on the repositoryâ€™s `main` branch and allow the workflowâ€™s `contents: write` permission and pushes to that branch. It uses GitHubâ€™s built-in token. The same workflow can be run from **Actions â†’ Daily Krillion â†’ Run workflow**, or by changing the solver on `main`. Runs are serialized. Re-running a solved day checks the record and exits without creating a new commit. [GitHub scheduling documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Vercel deployment

Import the public GitHub repository as a Vercel project, choose **Other**, and use the repository root. The checked-in `vercel.json` serves `public/` with no install or build step. With the Vercel CLI, run `vercel link` and `vercel --prod` from the root. [Vercel Git setup](https://vercel.com/docs/git)

The browser requests only the current dated JSON, and only after **Uncover**. A Vercel rewrite lets it read newly committed solution files from the public GitHub branch without waiting for a frontend redeployment. GitHubâ€™s raw-file CDN can take several minutes to reflect a commit. Forks should update the rewriteâ€™s repository and branch. No Vercel secret, database or paid API is needed by the daily job.

## Autonomous research and analysis

All schedules use New York time. The research and analysis jobs run independently of the solver, on standard Linux GitHub-hosted runners. The repository is public and the website stays on Vercel Hobby. The jobs need no external accounts, API keys, model, paid search or database. GitHub supplies its short-lived token to commit generated data. The workflows stage explicit data paths. Research data stays outside the website's public directory.

| Process | Schedule | Persistent output |
| --- | --- | --- |
| Daily research | 12:23 a.m. | `state/candidates.json`, `state/research.json` and an error log on unexpected failure |
| Daily solver | 12:43 a.m., midday recovery | Immutable dated solutions and `state/solver-events.json` |
| Performance analysis | After solver workflow completion and at 4:27 a.m. | `state/performance.json` |

Research reads the seven current public prompts when available and up to 30 prior dives for recurring weaknesses. It prioritizes categories by points missed, generates keyword and list queries, covers current rounds before supplementary searches, and favors supplementary providers with demonstrated score gains. It uses older weaknesses when today's prompts have yet to appear. Successful queries have a 28-day cooldown and the last 400 Wikipedia page IDs suppress redundant article requests.

Wikipedia list/table display names, Wikidata labels and aliases, GBIF species names and Open Library titles and authors provide independent candidate spellings. A monthly English Wiktionary title index supplies additional lexical candidates. Occupational prompts also activate the O*NET 31.0 job-title catalogue. The grader checks names from these sources using the solver's exact case-insensitive match. An earlier grade is evidence for retention only; each new puzzle requires a fresh check. [Wikimedia dumps](https://dumps.wikimedia.org/enwiktionary/latest/) Â· [Wikidata API](https://www.wikidata.org/wiki/Wikidata:Data_access) Â· [GBIF API](https://techdocs.gbif.org/en/openapi/) Â· [Open Library API](https://openlibrary.org/developers/api) Â· [O*NET 31.0 database, USDOL/ETA, CC BY 4.0](https://www.onetcenter.org/database.html)

The store deduplicates normalized names, filters baseline matches, and keeps each candidate's spelling, source URL, query, topic and discovery timestamp. A run admits up to 250 discoveries, reserving up to 40 places for exploration. Verified discoveries receive preference and tied scores share space across rounds. The store retains up to 6,000 names. Highest recorded grade, then recency, determines retention. Research stores only short names and provenance. Both runner caches are disposable.

The occupation generator combines modifiers and roles occurring at least four times in two-word job titles. For anatomy questions and broad physical descriptions, it matches animal names from Wiktionary with animal and body-part vocabulary from Princeton WordNet 3.0. Both strategies require the complete phrase to pass the dated grader. A second evaluation revisits one earlier missed round per run, with a 28-run cooldown. Its retrospective gains appear only under `replays`. After publication, `state/lessons.json` remembers selected names and up to three higher-valued alternatives per missed round for use on strictly later dives. It retains the most recent 180 dives. [WordNet license](https://wordnet.princeton.edu/license-and-commercial-use) Â· [NLTK corpus mirror](https://github.com/nltk/nltk_data/blob/gh-pages/packages/corpora/wordnet.zip)

Live research allows 12 generated queries and 52 HTTP attempts including grader and catalogue requests, spaces requests by at least 1.1 seconds, stops contacting a rate-limited host, and has a four-minute network window and a 12-minute job timeout. Baseline corpus downloads use the existing cache and retry policy. Search responses are limited to 4 MB. Optional catalogues have separate caps of 6â€“48 MB. The last 90 runs, 1,100 query records and 90 solver events are retained in each current snapshot. Git retains previous snapshots.

Run `python -m benchmarks.catalogues` for a retrospective comparison on the pinned KrillionHQ sample. It scores the original corpus against the same sampled answer tables as the added Wiktionary and O*NET names, adding prior trivia only after each date. This measures catalogue coverage on sampled tables with present-day dictionaries. Published daily gains come from the full grading tables and date-eligible pool.

Every new solution records each round's best baseline score, chosen score, source, and available ceiling in the same solve. A baseline miss counts as zero. Their difference measures additional points attributable to research on the same prompts. Earlier-format records contribute to the historical average with zero attributed gain. The analysis file lists daily scores, historical mean, source wins and extra points, and average gaps by category. The research log records queries, duplicates, new names, verification counts and errors. GitHub Actions records runner, test and Git publication failures.

The solver can use same-day discoveries that reached Git before its checkout. A missing or malformed optional pool falls back to the original search. Historical replays exclude future discoveries and discoveries later than an existing resultâ€™s verification timestamp. Research and analysis never edit solver code or published results. A verified 700 requires seven actual 100-point matches.

Run the processes from the repository root. For independent experiments, pass `--state .cache/trial` to both research and the solver, and `--output .cache/trial-results` to the solver. To exercise live requests and duplicate prevention on an ephemeral runner, select **Daily research â†’ Run workflow â†’ validate**. Validation writes only to disposable storage.

```sh
python -m krillion8.research
python -m krillion8
python -m krillion8.learning
python -m unittest discover -s tests -v
```

GitHub schedules use paired UTC times with a New York local-hour gate to accommodate daylight saving time. GitHub may delay or drop scheduled runs.
