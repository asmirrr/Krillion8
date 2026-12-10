# Krillion8

[Open Krillion8](https://krillion8.vercel.app) and press **Uncover** to see one verified answer for each of today’s seven Krillion prompts, in game order.

## How the solver works

The Daily Dive changes at midnight in New York. Players get 25 seconds per prompt. Many answers can be correct, and the game assigns their rarity tiers. Seven top-tier answers score 700 points. The publisher sometimes chooses the top answer for its story as well as its rarity. [Official game](https://krillion.io/) · [Official scoring FAQ](https://krillion.io/faq) · [Daily reset](https://krillionanswers.com/archive/)

1. Fetch the date-specific daily manifest from Microhx and the corresponding Krillion.vip archive page. Require the same date, seven round numbers, and identical prompt text in the same order. [Prompt manifest archive](https://github.com/Microhx/krillion-answers/tree/main/data/daily) · [Grading archive](https://krillion.vip/krillion-archives/)
2. Generate candidates by streaming English Wikipedia titles and redirects, including titles with their parenthetical disambiguator removed. Also enumerate country pairs from actual border relationships and names found in strictly earlier dives in a pinned historical corpus. The generator has no access to the target day’s scoring tables.
3. Check each candidate against the round-specific accepted spellings using case-insensitive equality. Retain the highest-scoring match per round. Break ties by shorter spelling, then lexical order. The verifier checks the archive’s reported entry count for each round and rechecks the selected canonical spelling and points.
4. Publish only when all seven rounds pass. Store the prompts, canonical answers, scores, candidate origins, source URLs and verification timestamp in `public/solutions/YYYY-MM-DD.json`. Each dated file is created atomically and an existing file is preserved.

Verification uses the public mirror’s recorded grades. The solver does not submit a game or leaderboard entry. Its score is the best found in its independent candidate pool. A new phrase absent from that pool can cost points. A round with zero verified matches, a disagreement between mirrors, or an unavailable source prevents publication for the date.

### Candidate data and credits

- English Wikipedia contributors supply the main-namespace title index. The first run downloads approximately 110 MB compressed and streams it from disk. Actions caches the dump by month. Delete the local `.cache/enwiki-titles.gz` to refresh it. [Wikimedia dumps](https://dumps.wikimedia.org/enwiki/latest/)
- Country borders and common names come from mledoze/countries, distributed under ODbL. [Countries dataset and license](https://github.com/mledoze/countries)
- Historical candidate spellings come from KrillionHQ’s Daily Dive Dataset, CC BY 4.0. The solver extracts short candidate names from the pinned snapshot. [StruggleYang/krillion-dataset](https://github.com/StruggleYang/krillion-dataset)
- Daily prompt metadata comes from Microhx. Its estimated popularity scores are excluded. Krillion.vip supplies the separate tier tables. Krillion and its prompts belong to their publisher. [Microhx data notice](https://github.com/Microhx/krillion-answers/blob/main/DATA-NOTICE.md) · [Krillion.vip](https://krillion.vip/krillion-archives/)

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

The **Daily Krillion** GitHub Action runs at **12:43 a.m. America/New_York**, allowing time for the two public mirrors to update after reset. The timezone setting follows daylight saving time. GitHub can delay scheduled runs. A single job pins its target date, retries temporary network failures, and retries unavailable puzzles after 2, 10, 20 and 30 more minutes. If the retry window expires, the run fails visibly and the site shows an availability message when uncovered. Earlier solutions stay in Git.

Enable Actions on the repository’s `main` branch and allow the workflow’s `contents: write` permission and pushes to that branch. It uses GitHub’s built-in token. The same workflow can be run from **Actions → Daily Krillion → Run workflow**, or by changing the solver on `main`. Runs are serialized. Re-running a solved day checks the record and exits without creating a new commit. [GitHub scheduling documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

## Vercel deployment

Import the public GitHub repository as a Vercel project, choose **Other**, and use the repository root. The checked-in `vercel.json` serves `public/` with no install or build step. With the Vercel CLI, run `vercel link` and `vercel --prod` from the root. [Vercel Git setup](https://vercel.com/docs/git)

The browser requests only the current dated JSON, and only after **Uncover**. A Vercel rewrite lets it read newly committed solution files from the public GitHub branch without waiting for a frontend redeployment. GitHub’s raw-file CDN can take several minutes to reflect a commit. Forks should update the rewrite’s repository and branch. No Vercel secret, database or paid API is needed by the daily job.
