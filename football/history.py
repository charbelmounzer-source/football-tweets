"""What was already told, in either list: one history for the daily drafts and the AI editor.

Three rules, applied by both (tweets.draft and editor.choose / editor.run):
  same fact    a fact id told in the last REPEAT_DAYS is not told again
  same story   nor the same story with a new number ("a 17-match run", then 18) in STORY_DAYS
  same subject a team or player is the subject of at most MAX_PER_SUBJECT tweets in
               SUBJECT_DAYS (today's included), whatever the kind of fact
"Told" means drafted or written by the editor, not posted: nothing knows yet what the owner posts.

Which rows count: the drafts of earlier days and the editor's tweets of earlier nights. The
editor works on the candidates of the last daily run (day D) during the night after it; the
drafts of that same day D are the other version of the same list, so they do not block it
(the owner posts one or the other). Drafts of day D see the editor's tweets of the night
before them.
"""

import csv
import os
import re
from collections import Counter
from datetime import date, timedelta

REPEAT_DAYS = 14
STORY_DAYS = 10
SUBJECT_DAYS = 7
MAX_PER_SUBJECT = 2

NAMES_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "names.csv")

# The same story told again with a new number has a new fact id; its story key leaves the
# number out: (fact id prefix, which parts identify it). Pattern facts (tweets.py) and scout
# facts (scout.py). Ids not listed are their own story ("luck|...|over|<team>" has no number).
STORY_PARTS = {"start": (1, 4), "run": (1, 2, 3), "pace": (1, 3), "player_run": (1, 3),
               "leader": (1, 3), "overtake": (1,),
               "season_pace": (1, 2, 3),          # season_pace|lg|metric|player|value
               "club": (1,),                       # club|stats|members: same thresholds, new member
               "vs_xg|players": (1,),              # vs_xg|players|min goals|top player: any cut
               "vs_xg|teams": (1, 2)}              # vs_xg|teams|luckiest|unluckiest: same luckiest


def story_key(fact_id):
    """'run|Serie A|scoring|8636|17' -> 'run|Serie A|scoring|8636': one story per team/player
    and pattern (any start of a team, any leader stat of a player...)."""
    parts = (fact_id or "").split("|")
    keep = STORY_PARTS.get("|".join(parts[:2])) or STORY_PARTS.get(parts[0])
    return "|".join([parts[0]] + [parts[i] for i in keep if i < len(parts)]) if keep else fact_id


_names = None


def _name_map():
    global _names
    if _names is None:
        _names = {}
        if os.path.exists(NAMES_FILE):
            with open(NAMES_FILE, encoding="utf-8-sig", newline="") as f:
                _names = {r["fotmob_name"].strip(): r["tweet_name"].strip()
                          for r in csv.DictReader(f) if r.get("fotmob_name") and r.get("tweet_name")}
    return _names


def subjects(name):
    """'Lazio / Fiorentina' or 'Inter v Torino' (a preview) -> both teams, casefolded;
    FotMob and tweet spellings agree."""
    out = set()
    for part in re.split(r" / | v ", name or ""):
        part = _name_map().get(part.strip(), part.strip())
        if part:
            out.add(part.casefold())
    return out


class Told:
    """The history: rows {id, run_date, subject} -> blocks(fact id), count(subject)."""

    def __init__(self, rows, today):
        today = today if isinstance(today, str) else today.isoformat()
        day = date.fromisoformat(today)
        since = lambda n: (day - timedelta(days=n)).isoformat()
        self.ids = {r["id"] for r in rows if r["id"] and r["run_date"] >= since(REPEAT_DAYS)}
        self.stories = {story_key(r["id"]) for r in rows if r["id"] and r["run_date"] >= since(STORY_DAYS)}
        self.per_subject = Counter(s for r in rows if r["run_date"] > since(SUBJECT_DAYS)
                                   for s in subjects(r.get("subject")))

    def blocks(self, fact_id):
        """-> 'same fact' / 'same story' / None."""
        if fact_id in self.ids:
            return "same fact"
        if story_key(fact_id) in self.stories:
            return "same story"
        return None

    def count(self, subject, extra=None):
        """Tweets about this subject in the window (+ `extra`, a Counter of today's picks)."""
        keys = subjects(subject)
        return max((self.per_subject[k] + (extra or {}).get(k, 0) for k in keys), default=0)

    def full(self, subject, extra=None):
        return self.count(subject, extra) >= MAX_PER_SUBJECT


def load(wh, today, drafts_before, editor_before):
    """Told rows of both lists from REPEAT_DAYS before `today`: drafts with run_date before
    `drafts_before`, editor tweets with run_date before `editor_before` (ISO dates)."""
    since = ((today if isinstance(today, date) else date.fromisoformat(today))
             - timedelta(days=REPEAT_DAYS)).isoformat()
    rows = [{"id": r["fact_id"], "run_date": r["run_date"], "subject": r["entity"]}
            for r in wh.read("tweets.drafts", ["fact_id", "run_date", "entity"], {"run_date": (">=", since)})
            if r["run_date"] < drafts_before]
    rows += [{"id": r["candidate_id"], "run_date": r["run_date"], "subject": r.get("subject")}
             for r in wh.read("tweets.editor", ["candidate_id", "run_date", "subject"], {"run_date": (">=", since)})
             if r["run_date"] < editor_before]
    return Told(rows, today)


def add_day(d, n):
    return ((d if isinstance(d, date) else date.fromisoformat(d)) + timedelta(days=n)).isoformat()
