"""Settings shared by the whole package. Everything can be overridden by environment variables."""

import os
from datetime import date

LEAGUES = {                       # our code -> league name used in every table
    "EPL": "Premier League",
    "La_Liga": "La Liga",
    "Serie_A": "Serie A",
    "Bundesliga": "Bundesliga",
    "Ligue_1": "Ligue 1",
}
FOTMOB_IDS = {"EPL": 47, "La_Liga": 87, "Serie_A": 55, "Bundesliga": 54, "Ligue_1": 53}
FOTMOB_SLUGS = {"EPL": "premier-league", "La_Liga": "laliga", "Serie_A": "serie",   # league page URLs
                "Bundesliga": "bundesliga", "Ligue_1": "ligue-1"}

# What FotMob has, by era (checked on all five leagues on 13 Nov 2026; nothing before 2010/11):
#   2020/21 ->         everything: player stats, team stats, every shot with xG
#   2016/17 - 2019/20  player stats (minutes, goals, assists, rating...) and team stats, no shots/xG
#   2010/11 - 2015/16  results, lineups, substitutions, and goal / card events that name the
#                      player but give no player id: goals are matched to the lineup by name
# Whatever an era does not have is stored as NULL (unknown), never 0.
FIRST_SEASON = int(os.environ.get("FOOTBALL_FIRST_SEASON", "2010"))
PLAYER_STATS_FROM = 2016     # a match from this season on must have player stats to be used
XG_FROM = 2020               # shots and xG from this season on

# Finished seasons that really had fewer matches than teams x (teams - 1)
SHORT_SEASONS = {("Ligue 1", 2019): "stopped in March 2020 (COVID), 279 of 380 matches played"}

PROJECT = os.environ.get("BQ_PROJECT", "football-model-494509")
LOCATION = os.environ.get("BQ_LOCATION", "EU")
DATASETS = {                      # logical name -> BigQuery dataset
    "raw": os.environ.get("BQ_DATASET_RAW", "football_raw"),
    "core": os.environ.get("BQ_DATASET_CORE", "football_core"),
    "tweets": os.environ.get("BQ_DATASET_TWEETS", "football_tweets"),
}

REQUEST_DELAY = 1.5          # seconds between FotMob requests (keep >= 1: it is a free site)
REFRESH_WINDOW_DAYS = 10     # played matches this recent are downloaded again (late corrections)
REFRESH_AFTER_HOURS = 20     # ...unless they were downloaded more recently than this
GIVE_UP_AFTER_DAYS = 14      # a played match still without usable details after this is not asked again
MAX_REQUESTS = 2000          # per run. What is left of the history is continued by the next run


def current_season(today=None):
    """Season start year: from July the new season (2026 = 2026/27)."""
    today = today or date.today()
    return today.year if today.month >= 7 else today.year - 1


def season_label(season):
    return f"{season}/{str(season + 1)[2:]}" if season is not None else None


def fotmob_season(season):
    """2026 -> '2026/2027', the way FotMob names a season."""
    return f"{season}/{season + 1}"
