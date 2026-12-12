# Context for the next session

State on 12 December 2026. `README.md` documents commands, tables, checks and tweet patterns;
this file has only what a new session needs on top: state, data facts, open items, rules.

## The project and the owner

FotMob data for the top 5 European leagues since 2010/11 → BigQuery → automatically drafted
tweets. End goal: post on X automatically. Today it only drafts.

Owner's wishes: FotMob as the only source, data fresh at least once a day, no CSV/local files,
BigQuery as the home of the data, simple code. Step-by-step changes, full file rewrites when
several things change, honest feedback over encouragement. He checks about once a week.

## State

- **History complete** (14 Nov): 85 league-seasons 2010/11-2026/27, 29,394 played matches,
  28,735 with details; the other 659 FotMob cannot give (probed again 14 Nov: answer
  `{"error":true,"message":"Data not found"}`). Nothing left to load.
- **Daily update** (GitHub Actions, cron 04:23 UTC, really starts ~11:30-12:50 UTC because of
  GitHub's delay): a few minutes, ~100 requests, **~1.1 GiB of BigQuery a day** (11 Dec; 0.66 in
  mid-November: the checks and drafts read a season that grows). All tweet
  patterns are on, incl. `overtake` / `pace` (they wait until no played match lacks a download).
- BigQuery project `football-model-494509`, datasets `football_raw`, `football_core`,
  `football_tweets`. Service account `football-pipeline@...` (Data Editor + Job User), key in
  repo secret `GCP_SA_KEY`.
- Weekly digest (14 Dec on): Monday issue `weekly-digest` assigned to the owner (`football/digest.py`,
  `weekly.yml`), ~0.03 GiB. Every command writes a `core.usage` row (queries, GiB; `tokens` for
  the editor): GiB per day is known from 11 Dec on, not before.
- **AI editor live** (11 Dec): `editor.yml` nightly 01:17 UTC, Claude Code on the owner's **Pro**
  subscription (secret `CLAUDE_CODE_OAUTH_TOKEN`, valid 1 year: renew ~Dec 2027 with
  `claude setup-token`; a first token was exposed in chat and revoked). First stored run 11 Dec
  (manual): 38 candidates, 5 tweets kept, 0 dropped, 22,862 tokens (2 input, 10,345 cache write,
  11,980 cache read, 535 output; ~$0.05 at API prices). Not measured yet against the Pro window
  (owner's rule: at most ~20% of one 5-hour window); measure once by a manual run right after a
  window reset, before setting a hard cap.
- Where the owner sees output: the **phone page** https://charbelmounzer-source.github.io/football-tweets/
  (GitHub Pages, rebuilt by both workflows from `tweets.editor` + `tweets.drafts`, last 7 days,
  Copy / Share buttons; `football/page.py`; live since 12 Dec, Pages source = GitHub Actions,
  owner checked it on his phone; Share button on a real phone not reported yet). Also Actions → run page (text) and the artifacts
  `tweet-drafts` / `editor-tweets`. Nothing is posted to X.
- **Repeat rules** (12 Dec, `football/history.py`): one history for drafts and editor: same fact
  14 days, same story 10 days, a team/player at most 2 tweets in 7 days; `tweets.editor.subject`
  added for it (NULL on the rows before 12 Dec). Counts drafted tweets, not posted ones.
- Failure alert: a failing `Daily update` opens an issue labelled `daily-failure` assigned to
  the owner, comments on repeat failures, closes on recovery (`football/alert.py`, reads `run.log`).
- **FotMob API locked 1 Dec 2026**: `api/data/...` answers 401 without a signed `x-mas` header.
  Since the fix of 3 Dec the client reads the public pages instead (`/leagues/<id>/overview/<slug>`,
  `/match/<id>`): their `__NEXT_DATA__` -> `props.pageProps` holds the same JSON the API gave, so
  `slim_league` / `slim_match` are unchanged. Pages are ~1.1 MB each (only the slim copy is stored).
  If the pages get locked too, go to the backup plan (next steps, 4). Do not forge `x-mas`.
- Leftover branches `probe-empty-pages-2010`, `probe-old-goals`, `probe-digest`, `docs-after-merge`:
  the owner deletes them (a cloud session cannot delete branches).

## Coverage by era (what FotMob has)

| Seasons | Data | Coverage |
|---|---|---|
| 2020/21 → | everything: player + team stats, shots, xG | all but 2 matches ("no player stats") |
| 2016/17-2019/20 | player + team stats, no shots/xG | 7,191/7,203 (Ligue 1 2019/20 has real gaps; COVID: 279 matches) |
| 2011/12-2015/16 | lineups, subs, goal and card events | complete (1 Ligue 1 2011/12 missing) |
| 2010/11 | same | 55-72% per league: ~6 in 10 matches of Jan-May 2011 have no page |

Before 2016/17 events carry player id 0 and only names; `model_lineups` matches them to the
lineup. Probe of 14 Nov over 10,311 matches: goals NULL in 30 (0.3%: scorer not in FotMob's
lineup, or events not adding up, mostly Juventus home games 2011-13), cards NULL in 103.
Known wrong values (owner: no fix wanted): Ulloa's 3 goals in 2015/16 missing (no player row),
one phantom own goal (Nancy 0-4 Monaco 2010/11). Some pre-2016 matches do have player stats:
there own goals are NULL (no shot data). Assists are NULL before 2016/17.
Unknown = NULL, never 0, never compared (`plus()`, `pace`, `overtake` respect this).

## How the daily refresh works (`football/pipeline.py`)

1. 5 league pages (current season) replace that league-season: new results come from here.
2. Current-season matches whose `match_id` is not in `raw.match` are downloaded and **appended**.
   No date window: a missed run is caught up by the next one.
3. Matches of the last 10 days, if our copy is older than 20 h, are downloaded again; stored only
   if the hash changed (then delete + rewrite of those matches, one season at a time).
4. Past-season matches not in `raw.match` (none left).
- No duplicates: append only for ids without rows; `raw.match` is written last, so a half-done
  run's leftovers (rows in `team_stats`) are rewritten, not appended; check H6 fails on a duplicate.
- An unusable page keeps a `raw.match` row (`problem`), so it is not asked again; within 14 days
  of kick-off it is retried (FotMob may not have published yet).
- More frequent runs need no code change. Cost scales with runs (most of the ~1 GiB is the
  checks and drafts reading history, not the download, not measured exactly): hourly would be
  ~16 GiB/day, too close to the quota; split a light update-only run from checks/drafts first.
  GitHub cron is late and unreliable; exact times would need e.g. Cloud Scheduler.

## BigQuery quota and cost

- Custom quota "Query usage per day" **20.48 GiB** (owner set it; keep it): 31 x 20.48 GiB is under
  the free 1 TiB/month, so queries cannot cost anything. Over the quota BigQuery refuses (resets
  08:00 UTC in winter), it does not bill. Billing so far: EUR 0.00.
- Storage a few GiB (free tier 10 GiB). Load jobs are free. GitHub Actions free (public repo).
- Owner's question: 50 GiB/day would be ~1.5 TiB/month → ~$3-4/month (needs the quota raised).
- Every command prints "BigQuery: N queries, X GiB billed": read it after a change.
- **BigQuery bills a DELETE by scanning the table**: never DELETE per batch on `raw.match`
  (13 Nov: hit the quota). Think of bytes scanned before adding a per-batch or per-day query.
  A full `rebuild` is the heaviest command: not on a day with other heavy work.

## Data facts (keep in mind when changing `model.py`)

- Own goals: trust the shot data (`isOwnGoal`, scorer's own team), not the event list.
- Abandoned matches: `finished` and `cancelled` both true, reason `aborted`; → `fixtures` as
  `cancelled`. Rayo Vallecano v Athletic Club is one (warning X1, listed with a 2026-12-09 date).
- A zero stat is left out of a player's stats. Unused subs have an empty `stats` list.
- Team xG is often lower than the sum of shot xG (D5 only warns the other way).
- Serie A 2022/23 has 381 matches (relegation play-off counted as a league match).
- The match answer is ~400 kB; `slim_match` keeps ~45 kB and every player stat key. Only the
  slim copy is stored and hashed.
- Already stored, not tweeted yet (no new download needed): `team_stats.xg_open_play` /
  `xg_set_play`, `player_matches.rating` and `minutes` (per-90 leaders), `shots.situation`
  (fast breaks). Physical stats (distance, sprints) are in `raw.match` payloads for some
  matches: key names and coverage not probed; would need a column + `rebuild`.

## Never verified

- FotMob's tolerance over months of daily runs (5,000 requests in one run worked).
- Which side `isHome` means on an old own-goal event (counted for the team that benefits).
- Postponed matches: none seen; status derived from time (kick-off 48 h ago, no result).
- What FotMob's "tackles" (attempted or won) and "dribbles" count.
- FotMob spellings in `config/clubs.csv` for clubs not in a top league this season.

## Next steps

1. **Tweet quality and content** (started 11 Dec). Review of 8 days of drafts: ~1 in 4 worth
   posting; "start" was 34% of drafts and named "best starts" for bottom sides; stories repeated
   with a new number every few days. Fixed (start vs league table, 10-day story rule, 20% per
   pattern, higher bars for previews / overtakes; 12 Dec: one repeat history for drafts and
   editor, see State). Plan agreed with the owner, in order:
   (a) DONE 11 Dec: the scout (`football/scout.py`, table `tweets.candidates`, ~160 a day:
   all pattern facts + ~30 cross-league ones; tested on real data, its numbers matched the
   owner's StatMuse examples; costs ~0.04 GiB a day); (b) DONE 11 Dec: chart engine (`football/charts.py`: bars, dumbbell,
   venn from the scout's specs; dark house style; checked by eye on real data; to add later:
   season-by-season lists, xG table, shot maps, radar); (c) DONE 11 Dec: the AI editor (`football/editor.py`, `config/editor_prompt.md`,
   table `tweets.editor`; see State). Half pattern / half scout facts in its list (their scores
   are not on one scale). Ideas if it proves cheap: more candidates, a second pass to polish;
   (d) NEXT: 2-week trial from 13 Dec, owner compares editor tweets with the normal drafts;
   open owner decisions: chart footer ("Data: FotMob" now, or nothing, or his X handle); (e) an
   "explorer" agent with a byte-capped query tool. Style guide from the owner (11 Dec): a
   two-player percentile radar, a Venn "one of one" (10+ goals / 10+ assists / 80+ shots), a
   goals-vs-xG dumbbell, a ranked G+A list with medals, a "top scorer by season ... It's
   December." list. Chart-first with tiny captions, cross-league, plus well-written text-only
   tweets; these ADD to the existing patterns (form, starts, streaks), not replace them. No
   player photos or drawn faces (rights). Radar needs player positions: not stored yet (check
   whether `raw.match` payloads keep them before adding a column).
2. **Dead man's switch** for a run that never starts (GitHub pauses schedules after 60 days
   without repo activity): owner creates a free healthchecks.io check, saves its ping URL as a
   repo secret; the daily job pings it on success.
3. **Auto-posting to X**: `football_tweets.drafts` has `status`, `posted_at`, `tweet_id`. Needs an
   approval step first; posting pauses on any failure. Owner: not now.
4. **Backup source only if FotMob breaks** (not to build now). FotMob has no official API (its
   terms forbid automated retrieval; it broke tools in 2024 with a new header, and our API access on 1 Dec 2026). Plan: Sportmonks
   (licensed; ~EUR 29/month + xG add-on, check prices, try the free trial), keep FotMob ids as
   house ids with mapping tables (teams by name, matches by league + date ±1 + teams + score,
   players inside linked matches; doubtful = unlinked = no tweet), a new xG model = new xG era.
   ~3-5 days of work. `football_raw` keeps the whole history whatever happens.

## How to work in this repo

```bash
python -m pip install pytest && python -m pytest tests -q     # no network, no BigQuery
python -m football <command> --backend sqlite --db try.db      # local file instead of BigQuery
```

- All state is in the warehouse; `football/warehouse.py` has a BigQuery and a SQLite backend
  with the same operations. Transformations are in Python, no dialect-specific SQL.
- Schemas in `football/schemas.py` (adding a column there is enough; `rebuild` fills history).
- FotMob field paths only in `football/model.py` (`slim_league`, `slim_match`);
  `tests/fake_fotmob.py` produces the same shapes: change both together.
- Changes go on a branch with a pull request; the owner merges.
- A cloud session cannot reach fotmob.com or BigQuery directly. To see real data: a temporary
  workflow on a branch (trigger `push`, secret `GCP_SA_KEY` if BigQuery is needed) that only
  **reads** and prints to the log; read it with `gh run view --log`. Never write to the real
  project from a branch. Examples: branch `probe-old-goals` (`scripts/probe_old_goals.py`).
  Put probes on the session's own branch and delete them before the pull request: on 11 Dec
  the owner merged a probe branch's "Compare & pull request" by mistake (#29, harmless).
  A probe must not call `python -m football ...` on BigQuery (it runs `ensure()` and writes a
  `core.usage` row): call the functions from a script instead, as `scripts/probe_*.py` did
  (git history of 11 Dec). Images can be read back by printing them base64 to the log.
- The *Tests* workflow installs `pytest matplotlib` only, not `requirements.txt`: add a new
  test-time dependency there too (the chart engine broke it on 11 Dec).
- Test on real data before a pull request (the first Understat build was not, and broke).
  For tweets: a branch workflow running `python -m football tweets --dry-run --date ... --md d.md`
  (reads only, ~0.1 GiB) and printing `d.md`. Workflow artifacts cannot be downloaded from a
  cloud session (blob host blocked); logs can.
- Workflow runs: one running + one waiting per concurrency group `daily-update`; queueing more
  cancels the waiting one. Manual runs: input "Request cap" up to 5,000 (~2 h); the update step
  stops at 160 min so a hung run still raises the alert.

## Owner's machine

Windows, Git Bash, repo at `~/OneDrive/Desktop/projects/football-tweets`. Use
`python -m pip ...` (pip not on path); `gh` not installed (GitHub through the browser);
`truststore` needed (in `requirements.txt`, hooked in `football/fotmob.py`); `gcloud` installed
with application-default credentials. He pastes several commands at once: avoid prompts
(`--quiet`). FotMob never tried from his connection.
