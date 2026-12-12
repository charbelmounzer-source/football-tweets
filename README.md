# Football tweets: top 5 leagues, fresh every day

FotMob data for the Premier League, La Liga, Serie A, Bundesliga and Ligue 1, from 2010/11,
loaded into BigQuery every day, checked, and turned into tweet drafts.

## What FotMob has, by era

FotMob lists every season of the five leagues back to 2010/11 (nothing before), with all
results and tables. What a match page holds depends on the era (checked on all five leagues
on 13 Nov 2026):

| Seasons | Results, tables | Lineups, goal scorers, cards | Player stats (minutes, goals, assists, rating...), team stats | Shots, xG |
|---|---|---|---|---|
| 2020/21 → | ✅ | ✅ | ✅ | ✅ |
| 2016/17 – 2019/20 | ✅ | ✅ | ✅ | — |
| 2010/11 – 2015/16 | ✅ | ✅ ¹ | — | — |

¹ The events of these matches name the scorer but carry no player id: scorers and cards are
matched to the lineup by name. If one name does not match, or the goals do not add up to the
final score, that match's goals (or cards) are NULL. On a real sample, all 94 matches
matched. Assists are not taken from the events (they disagreed with the official stats in 2 of
34 later matches), so assists start in 2016/17. About 1 match in 4 of 2010/11 has an empty
page: results only. Ligue 1 2019/20 stopped in March 2020 (COVID): 279 matches.

**What an era does not have is NULL (unknown), never 0**, and nothing is compared over
seasons where it is unknown: a record on goals can go back to 2010/11, on assists to 2016/17,
on xG to 2020/21. `config.py`: `FIRST_SEASON`, `PLAYER_STATS_FROM`, `XG_FROM`, `SHORT_SEASONS`.

```
FotMob ──► football_raw      the answers, reduced to what is used
       └─► football_core     matches, fixtures, team_matches, standings,
                             team_stats, player_matches, shots  + quality_checks, runs, usage
                 └─► football_tweets.drafts     today's drafts (also the "already said" history)
```

One source, no local files: all state is in BigQuery, so the job runs from anywhere and picks
up where it stopped.

## What runs every day

`python -m football daily` (GitHub Actions, 04:23 UTC — `.github/workflows/daily.yml`):

1. **Update**, within a cap of 2,000 requests, 1.5 s apart:
   - the current season's league data for the 5 leagues (results, fixtures, league table);
     past seasons back to 2010/11 once;
   - match details (team stats, players, shots) for every played match of this season not
     loaded yet;
   - match details again for matches of the last 10 days, stored only if FotMob changed them;
   - match details of past seasons, most recent first, until the history is complete.
2. **Checks** — 14 data-quality checks (coverage of every season, details of the current one), stored in
   `football_core.quality_checks`. An *error* stops the run before any tweet is drafted.
3. **Tweet drafts** — the best 25 facts across the 5 leagues go to `football_tweets.drafts`
   and to the run's summary page on GitHub.
4. **Scout** — every fact of the day goes to `football_tweets.candidates` for the editor: all
   the draft patterns' facts (not only the 25) plus the scout's own, mostly across the five
   leagues (`football/scout.py`): top-5 lists (goals + assists, dribbles, chances created...,
   per 90 too), team lists (form over the last 6, points, goals, fewest conceded, xG per game),
   "one of one" clubs (the only player above round thresholds in 2-3 stats of different
   kinds), goals vs xG for every top scorer, points vs expected points, and a league leader
   already on a total that won whole past seasons. Each carries its numbers and, when a chart
   tells it better, a chart spec. The scout's list is on the run's summary page too.
5. **Charts** — the charts of the 15 best candidates that have one are drawn as PNG
   (1600 x 900, `football/charts.py`, matplotlib): ranked bars, goals vs xG dumbbells,
   "one of one" Venn diagrams. One house style: dark background, one blue accent, the
   name in white and the team in grey, no player photos or drawn faces. Every number on a
   chart is a number of the candidate. They are in the run's `tweet-drafts` artifact
   (folder `charts/`).

**Every night** the *AI editor* workflow (`.github/workflows/editor.yml`, 01:17 UTC,
`football/editor.py`) gives Claude Code, on the owner's subscription (secret
`CLAUDE_CODE_OAUTH_TOKEN`), the best ~40 candidates of the last daily run (half pattern facts,
half scout facts, at most 6 per kind, no repeat by the rules below), its own tweets of the last
14 days and the style rules of `config/editor_prompt.md` (edit that file to change its voice). Claude answers with ~5
tweets, each with or without the candidate's chart. Python keeps a tweet only if its candidate
exists, it fits in 280 characters, **every number in it appears in the candidate's own
line or data** and its team or player is not over the weekly limit below; the rest are
dropped, never fixed. Kept tweets go to `football_tweets.editor`,
their charts to the run's `editor-tweets` artifact, the tokens used to `core.usage`. One
Claude turn, no tools, Sonnet: ~23,000 tokens a night (first real test, 11 Dec). If it fails,
only that night's editor tweets are missing.

**The phone page** — after each of the two workflows, `python -m football page --out site`
(`football/page.py`) writes one page with the tweets of the last 7 days, newest day first: the
AI editor's tweets with their charts (redrawn from the stored specs), then the daily drafts.
Each tweet has a *Copy* button and a character count; a tweet with a chart also has *Share*,
which hands the picture and the text to the phone's share sheet (pick X: the post opens with
the chart attached; the text is also put on the clipboard in case X drops it). The workflow
publishes it with GitHub Pages at **https://charbelmounzer-source.github.io/football-tweets/**
(public like the repository, not indexed by search engines). It reads two small tables (a few
MB). A page that cannot be built never fails the run: the previous page stays online.

Once the history is loaded a day costs about 100 requests (3 minutes) in season. On BigQuery,
new matches are appended (free load jobs); only matches already stored are deleted and
rewritten, one season at a time, so a day scans little (a DELETE is billed by the bytes it
scans). Only what
changed is rewritten: one league-season, or the matches touched. A failed request is retried
(15 s, 30 s, 60 s); a league that stays down is skipped and reported, the others load. An
answer that is empty, for another season, or has lost results is refused and the previous
data stays.

**The first load is long.** 2020/21 on was loaded on 11-13 Nov 2026 (about 11,200 matches).
The seasons 2010/11 to 2019/20 add about 18,200 matches, one request each: about ten runs of
2,000 requests, an hour each. The daily schedule does it by itself in ten days; running the
workflow by hand does it sooner. Their results and tables arrive in the first run (50
requests). `python -m football status` shows what is left ("to load"). Until every match is
downloaded, tweets that need a player's full history (`overtake`, `pace`) are switched off;
everything else works throughout, and team records use the older results at once.

## Set up (once)

1. **Billing on the BigQuery project.** The pipeline uses `DELETE`/`INSERT`, which the
   BigQuery sandbox refuses, and sandbox tables expire after 60 days. With billing enabled
   this volume (about 1 GB) stays inside the free tier (10 GiB storage, 1 TiB queries a month).
2. **Service account** with roles *BigQuery Data Editor* and *BigQuery Job User*; create a
   JSON key and save it as the repository secret `GCP_SA_KEY`
   (Settings → Secrets and variables → Actions).
3. **AI editor** (optional): on a computer with Claude Code, run `claude setup-token` (signs in
   with a Claude subscription, prints a token valid for a year) and save the token as the
   repository secret `CLAUDE_CODE_OAUTH_TOKEN`. Never paste it anywhere else. Without the secret
   the *AI editor* workflow fails and nothing else is affected.
4. **Phone page**: Settings → Pages → *Build and deployment* → Source: **GitHub Actions**
   (once). Then open the address above on the phone and *Add to Home Screen*. Until this is
   set, the *page* job of both workflows fails (red cross on the run; the tweets are unaffected).
5. **Run it**: Actions tab → *Daily update* → *Run workflow*. Or from a laptop:
   ```bash
   python -m pip install -r requirements.txt
   gcloud auth application-default login
   python -m football daily --md drafts.md
   python -m football status
   ```

The project id is read from `$BQ_PROJECT` (repository variable `BQ_PROJECT`), default in
`football/config.py`. Tables of the previous (Understat) version that are empty are replaced
by the new ones automatically; a table that has rows is never dropped.

## Commands

```bash
python -m football daily                      # update + checks + drafts
python -m football update                     # download and load only
python -m football update --max-requests 500  # a smaller slice
python -m football check                      # checks only (exit code 1 on errors)
python -m football tweets --top 25 --md drafts.md --candidates-md candidates.md --charts-dir charts
python -m football tweets --date 2026-10-20   # as if today were that day
python -m football tweets --dry-run --md d.md # find and show the drafts, store nothing
python -m football status                     # coverage per league-season, what is left
python -m football rebuild                    # re-make core tables from raw.* (no download)
python -m football digest --md digest.md      # the week in review (last 7 days)
python -m football editor --dry-run --md e.md # the AI editor (needs Claude Code and a token)
python -m football page --out site            # the phone page (site/index.html + charts)
```

`rebuild` is needed once after a new column is added to `player_matches` or `team_stats`:
the stored FotMob answers already hold the value, so the history is filled without asking
FotMob again (about 10 minutes on BigQuery). On GitHub: *Daily update* → *Run workflow* →
tick **rebuild**.

Add `--backend sqlite --db try.db` to any command to work in a local file instead of BigQuery.
`--leagues EPL,La_Liga` limits a run to some leagues (codes: `EPL`, `La_Liga`, `Serie_A`,
`Bundesliga`, `Ligue_1`). The first season is `FIRST_SEASON` in `football/config.py`.

## Tables (`football_core`)

Seasons are stored by start year (`2026` = 2026/27); `season_label` gives `2026/27`. Ids
(match, team, player, shot) are FotMob's. Times are UTC.

| Table | One row per | Main columns | Comes from |
|---|---|---|---|
| `matches` | played match | league, season, date, kickoff_utc, round, home/away team, goals, result (H/D/A) | league data |
| `fixtures` | match without a result | same, plus status: `upcoming`, `awaiting_result` (kicked off < 48 h ago), `postponed`, `cancelled` (abandoned) | league data |
| `team_matches` | team × played match | home_away, opponent, goals_for/against, result (W/D/L), points | league data |
| `standings` | team × league-season | position, played, wins, draws, losses, goals, points, and FotMob's season **xg, xga, xpts** | league data |
| `team_stats` | team × match | xg, xga, npxg, npxga, xgot, shots, shots_on_target, shot_goals, big_chances, big_chances_missed, xg_open_play, xg_set_play, possession, corners, touches_in_box, keeper_saves | match details |
| `player_matches` | player × match he played in | team, started, minutes, goals, penalty_goals, own_goals, assists, shots, shots_on_target, xg, npxg, xgot, xa, key_passes (chances created), big_chances_created, big_chances_missed, touches, touches_in_box, dribbles, tackles, interceptions, recoveries, duels_won, aerials_won, passes_final_third, yellow, red, rating; goalkeepers also saves, goals_conceded, xgot_faced, goals_prevented (NULL for outfield players) | match details |
| `shots` | shot | minute, period, player, team, result (`Goal`, `AttemptSaved`, `Miss`, `Post`), on_target, blocked, own_goal, xg, xgot, x, y, inside_box, situation, shot_type | match details |
| `quality_checks` | check × run | level, row_count, status, sample — view `latest_checks` = last run | |
| `runs` | pipeline run | requests, matches new / corrected / of past seasons, seconds, errors | |
| `editor` (`football_tweets`) | AI editor tweet | run_date, rank, candidate_id, kind, text, chart, evidence, tokens, status | |
| `usage` | command run | command, queries, gib_billed (BigQuery), tokens (Claude, the editor) | |

Views: `teams`, `players`, `player_seasons` (season totals added up from `player_matches`),
`latest_checks`.

`football_raw.league` and `football_raw.match` keep the latest answer for each league-season
and match, reduced to the parts that are used (a match goes from about 400 kB to 45 kB), so
any table can be rebuilt without downloading. `football_tweets.drafts`: run_date, rank, score,
type, league, entity, text, length, evidence (JSON), fact_id, status (`draft` now; `posted`,
`tweet_id`, `posted_at` are there for auto-posting). `football_tweets.candidates`: run_date,
rank, score, source (`pattern` or `scout`), kind, scope, subject, team, headline (the fact in
plain words), data (JSON), chart (JSON spec or NULL), candidate_id.

Things to know about the data:
- **xG is Opta's model** (FotMob's supplier). Shot positions `x`, `y` appear to be in metres on a
  105 × 68 pitch, `x` towards the goal attacked (FotMob does not document them).
- **Results are complete from the first run; xG and players arrive match by match.** A match
  has `team_stats`, `player_matches` and `shots` rows only once its details are loaded.
  Before 2016/17, `player_matches` has one row per player who played (starters and
  substitutes who came on) with `started`, `goals`, `own_goals`, `yellow`, `red`; every other
  column is NULL, and `team_stats` rows are all NULL. In 2016/17 – 2019/20, xG, xGOT,
  penalty goals and own goals are NULL (no shot data), and a stat FotMob leaves out is NULL.
- **Own goals** are in `shots` with `own_goal = 1` and the team of the player who scored it;
  they are not counted in his `goals` or in `shot_goals`. Goals follow the shot data: now and
  then FotMob's match page credits an attacker where the shot data records an own goal.
- A team's xG can be lower than the sum of its shots' xG (several shots of one attack).
- FotMob leaves a player stat out when it is zero; the pipeline stores 0 for shots, xG, xA
  and key passes when the match has shot data (2020/21 on), NULL otherwise.
- No PPDA, no "deep" passes, no pre-match forecast, no per-match expected points: FotMob does
  not publish them. Expected points exist per season (`standings.xpts`).

## Checks

| Id | Level | Catches |
|---|---|---|
| F1 | error | a league not downloaded in the last 36 hours (warning in July–August) |
| M1 | error | a match id present twice, or in both `matches` and `fixtures` |
| M2 | error | a played match without exactly 2 team rows |
| S1 | warn | FotMob's league table disagrees with the results (played, points) |
| F2 | error | recent matches (last 7 days) suddenly without xG or player minutes: FotMob changed its format without failing |
| F3 | error | more than 10 matches past kick-off (2+ days) still without a result: FotMob stopped updating results |
| H1 | error | a league-season (any season) lists fewer matches than teams × (teams − 1) |
| H2 | error | a finished season with less than 98% of its matches played (except `SHORT_SEASONS`), or too few of its downloaded matches with player stats: 98% from 2020/21, 95% in 2016/17 – 2019/20 (FotMob is patchier there: Ligue 1 2019/20 has 7 of 279 without) |
| H3 | warn | a played match (2+ days old) whose details are not downloaded yet (expected while the history loads) |
| H4 | warn | from 2020/21, a league-season with more than 2% of detailed matches without xG |
| H5 | warn | before 2016/17, a finished season with less than 60% of its matches with a lineup |
| H6 | error | a match whose details are stored twice (more than 2 team rows); repair with `rebuild` |
| D1 | warn | a match played 2+ days ago without player details |
| D2 | warn | score ≠ players' goals + own goals |
| D3 | warn | a player's goals ≠ his goals in the shot data |
| D4 | warn | a team without exactly 11 starters |
| D5 | warn | a team's xG is higher than the sum of its shots' xG by more than 0.3 (shots missing) |
| X1 | warn | postponed or cancelled fixtures |

The H checks cover every season loaded, each against what its era should have; the others
the current season. Each run also prints two lines: matches with details per era, and
league-seasons, played matches, how many have details. A match FotMob has no details for
(two since 2020/21 on 13 Nov 2026) is accepted: below 2% of a season it is not a hole.
`python -m football status` shows the same per league-season (data era, teams, expected,
played, details, unusable, no xG, coverage, to load).

## Alerts

When the daily run fails, the workflow opens an issue labelled `daily-failure`, **assigned to
the repository owner**, so GitHub emails him (and notifies the GitHub app). The issue says in
plain words what happened, from the run's log (`football/alert.py`): FotMob refusing our
requests (403/429), FotMob answering in another format, FotMob not answering, unexpected league
data, a failed data check (listed, with what it means), a BigQuery problem, or an unexpected
error, with the last relevant log lines and a link to the run. A new failure while the issue is
open is added as a comment; the first successful run closes it with "Recovered".

A failure is also how a silent change at FotMob reaches you: checks F2 and F3 turn "FotMob
answers but something is missing" into an error. An error never drafts tweets.

Every Monday the *Weekly digest* workflow (`.github/workflows/weekly.yml`,
`football/digest.py`) opens an issue labelled `weekly-digest`, assigned to the owner, and closes
last week's: daily runs OK or missing, new and corrected matches, data-check errors and
warnings, drafts and candidates per day, the top draft and the best scout fact of each day,
BigQuery GiB per day and, once the AI editor runs, its Claude tokens. It reads a few MiB. A day
without a run is flagged, which partly covers the gap below (a week late).

Not covered yet: a run that never starts (GitHub pauses scheduled workflows after 60 days
without repository activity, or an Actions outage). A free "dead man's switch" service
(healthchecks.io) can email when no successful run has checked in for 30 hours: see CLAUDE.md.

## Tweet drafts

Ten fact patterns, each run over every team and player:

| Pattern | About | Example |
|---|---|---|
| `contrast` | team | top 3 for one stat, bottom 5 for its partner (shots vs conversion, xG vs goals...) |
| `streak` | team | droughts that just ended; unbeaten / winning / winless / losing / scoring runs |
| `start` | team | best or worst start after N matches since a season 3+ years ago (2+ of the team's seasons in the league after it; a best start must be in this season's top third, a worst one in the bottom third) |
| `luck` | team, player | goals vs xG, points vs xPts, shot-stopping (conceded vs xGOT against), finishing |
| `preview` | fixture | head-to-head runs before next week's matches (winless in 6+, won 5+, unbeaten in 8+ meetings) |
| `overtake` | player | a scorer passes his league tally (10+ goals) for a previous club |
| `player_streak` | player | scored (or scored/assisted) in N appearances in a row |
| `pace` | player | most goals / assists / goal involvements after N team matches since someone last had as many |
| `performance` | player | last matchday: hat-tricks, 3+ assists, goalkeeping (goals prevented on xGOT) |
| `leader` | player, team | season leader with a clear gap (25% and 3 ahead): chances created, big chances, xA, dribbles, tackles, interceptions, goals prevented; teams: big chances missed, set-piece goals |

Score = rarity × context (1.5 played on the last matchday, 1.3 plays next) × club popularity
(`config/clubs.csv`: club as FotMob spells it, hashtag, popularity 1–3). At most 20% of the
drafts from one pattern. Drafts over 280 characters as X counts them (emoji = 2) are dropped. On a quiet day that can
mean fewer than 25 drafts. Player names are FotMob's, except those renamed in
`config/names.csv` ("Kylian Mbappe Lottin" -> "Kylian Mbappé").

**No repeats** (`football/history.py`, one history for the drafts and the AI editor: a story
told in either list is blocked in both):
- the same fact is not told again for 14 days;
- nor the same story with a new number for 10 days (a run one match longer, another start
  stat of the same team, another leader stat of the same player, a "one of one" club with a
  new member, a top-scorer pace one goal higher...);
- a team or player is the subject of at most 2 tweets in 7 days, whatever the kind of fact
  (a preview counts for both teams).
"Told" = drafted or written by the editor, not posted (nothing knows yet what is posted). The
editor runs the night after the daily run whose candidates it reads: that day's drafts are the
other version of the same list and do not block it; anything older does. Tested on real data
(12 Dec): it removed Barcelona (4 drafts that week), Lazio and Manchester United from that
day's drafts, and 19 of 34 facts from the editor's list, most of them drafted on earlier days.

Rules that keep the numbers true:
- **A "since" claim names a season when it really happened.** "The most since X had 9 in
  2022/23", "their best start since 2021/22 (20 then)", "their longest since 2023/24": the
  named season is the most recent one in the data in which the same level was reached, and
  nobody has reached it since. If nobody in the data reached it, the last time is before
  2020/21 (or never) and is unknown: no claim is made. A tweet never says "since 2020/21"
  only because the data starts there; counts bounded by the data start ("his 5th hat-trick
  since 2020/21") and "for the first time in our data" are not used either.
- A run that goes back to the first match in the data is not tweeted: its real length is unknown.
- Season xG, xG against and expected points are FotMob's league-table figures, used only when
  the table counts as many matches as the results do.
- Shot-based stats need every match of the team to have its details.
- Player season totals (`finishing`, runs, leaders) need every match of the league this season
  downloaded; `overtake` and `pace` need every match of every loaded season, and `overtake`
  never names a previous club the player may have joined before the data starts.
- A match FotMob has no details for leaves a hole only in its two teams' player totals of
  that season: those players are left out of season totals and `overtake`, and a `pace`
  record must beat a total from such a team-season by 2, not 1.
- A leader stat waits until its column is loaded for every match of the season (`rebuild`).
- The named season must be 2+ seasons back for a run, 3+ for a start ("the longest since
  last season" is no story). A promoted team's first
  clean sheet or win says "for the first time this season, at the Nth attempt".
- Each punch line belongs to one meaning ("Hard to beat" only on unbeaten runs, "Wasteful"
  only where chances were missed).
- An xG "start" compares only seasons whose first matches all have their details.
- No "last matchday" facts when the latest result is more than 10 days old (summer, breaks).

## Development

```bash
python -m pip install pytest && python -m pytest tests -q
```

The tests run the whole flow on a simulated FotMob (`tests/fake_fotmob.py`, same JSON shapes
as the real answers) with the SQLite backend: no network, no BigQuery.

| Path | Role |
|---|---|
| `football/fotmob.py` | download client: pace, retries, request cap |
| `football/model.py` | FotMob answer → reduced copy → table rows (pure functions) |
| `football/schemas.py` | every table and column type |
| `football/warehouse.py` | BigQuery and SQLite backends, views |
| `football/pipeline.py` | the incremental update |
| `football/checks.py` | data-quality gate |
| `football/tweets.py` | fact patterns, scoring, drafts |
| `football/scout.py` | every candidate fact of the day, cross-league kinds, chart specs |
| `football/charts.py` | chart specs → PNG in the house style |
| `football/editor.py` | the AI editor: prompt, Claude call, number check |
| `football/digest.py` | the weekly review (Monday issue) |
| `football/page.py` | the phone page (GitHub Pages) with Copy / Share buttons |
| `football/history.py` | the repeat rules shared by the drafts and the editor |
| `football/cli.py` | the commands |
| `config/clubs.csv` | hashtags and popularity — edited by hand |
| `config/editor_prompt.md` | the AI editor's instructions and style — edited by hand |
| `config/names.csv` | player names as tweets should write them, when FotMob's are odd — edited by hand |

## Limits

- **FotMob has no official API.** The pipeline reads the JSON inside its public pages
  (`/leagues/<id>/overview/<slug>` and `/match/<id>`, since its `api/data` endpoints were
  locked on 1 Dec 2026). It can change or be closed without
  notice, and its terms do not grant this use. Keep the 1.5 s delay and one run at a time. If
  it starts refusing GitHub's servers, run the same command from a computer — nothing else
  changes.
- History starts in 2010/11: FotMob lists nothing earlier. Shots and xG start in 2020/21,
  player stats in 2016/17 (all five leagues checked).
- The old datasets `football_tm`, `football_index` and `football_us` in BigQuery are not used
  any more and can be deleted by hand.
- GitHub pauses scheduled workflows after 60 days without repository activity; it emails you first.
- The AI editor uses the owner's Claude subscription: its token expires after a year (renew with
  `claude setup-token`, then update the secret `CLAUDE_CODE_OAUTH_TOKEN`), and its runs share the
  plan's usage limits with the owner's own use of Claude.
