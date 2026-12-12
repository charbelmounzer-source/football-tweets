"""One history for both lists: same fact, same story, same team/player (history.py)."""
import json
from collections import Counter
from datetime import timedelta

from football import editor, history, scout, tweets
from football.tweets import Data
from conftest import NOW

TODAY = NOW.date()
quiet = lambda *_: None


def day(n):
    return (TODAY + timedelta(days=n)).isoformat()


def test_scout_stories_leave_the_changing_part_out():
    k = history.story_key
    assert k("season_pace|La Liga|goals|42|15") == k("season_pace|La Liga|goals|42|16")
    assert k("club|goals+assists|1+2") == k("club|goals+assists|1+3")
    assert k("club|goals+assists|1+2") != k("club|goals+shots|1+2")
    assert k("vs_xg|players|15|Kane") == k("vs_xg|players|18|Mbappé")
    assert k("vs_xg|teams|Chelsea|Lazio") == k("vs_xg|teams|Chelsea|Spurs")
    assert k("vs_xg|teams|Chelsea|Lazio") != k("vs_xg|teams|Barcelona|Lazio")
    assert k("top5_list|goals|total|42") == "top5_list|goals|total|42"


def test_subjects_split_pairs_and_agree_on_spelling():
    assert history.subjects("Lazio / Fiorentina") == {"lazio", "fiorentina"}
    assert history.subjects("Inter v Torino") == {"inter", "torino"}
    assert history.subjects("Kylian Mbappe Lottin") == history.subjects("Kylian Mbappé")
    assert history.subjects(None) == set()


def test_windows_of_the_three_rules():
    rows = [{"id": "run|Serie A|scoring|7|17", "run_date": day(-12), "subject": "Inter"},
            {"id": "luck|La Liga|xg|over|8", "run_date": day(-13), "subject": "Barcelona"},
            {"id": "a", "run_date": day(-2), "subject": "Barcelona"},
            {"id": "b", "run_date": day(-6), "subject": "Barcelona"},
            {"id": "c", "run_date": day(-7), "subject": "Real Madrid"},
            {"id": "d", "run_date": day(-1), "subject": "Real Madrid"}]
    told = history.Told(rows, TODAY)
    assert told.blocks("luck|La Liga|xg|over|8") == "same fact"            # 13 days ago: within 14
    assert told.blocks("run|Serie A|scoring|7|18") is None                 # same story 12 days ago: past 10
    assert told.blocks("a") == "same fact"
    assert told.full("Barcelona")                                          # 2 in the last 7 days
    assert not told.full("Real Madrid")                                    # 7 days ago is outside
    assert told.full("Real Madrid", Counter({"real madrid": 1}))           # ...but with one today


def test_drafts_never_name_a_team_or_player_more_than_twice_in_a_week(loaded):
    wh, _, _ = loaded
    for n in range(-6, 1):
        tweets.draft(wh, TODAY + timedelta(days=n), log=quiet)
    per = Counter(s for r in wh.read("tweets.drafts") for s in history.subjects(r["entity"]))
    assert per and max(per.values()) <= history.MAX_PER_SUBJECT


def test_a_story_drafted_earlier_is_not_offered_to_the_editor(loaded):
    wh, _, _ = loaded
    yesterday = TODAY - timedelta(days=1)
    tweets.draft(wh, yesterday, log=quiet)                     # drafted the day before the candidates
    d = Data(wh, None, TODAY)
    tweets.draft(wh, TODAY, data=d, log=quiet)
    scout.collect(wh, d, TODAY, log=quiet)
    drafted_before = {history.story_key(r["fact_id"]) for r in wh.read("tweets.drafts") if r["run_date"] < TODAY.isoformat()}
    prompts = []

    def ask(prompt):
        prompts.append(prompt)
        return "[]", 0, {}
    editor.run(wh, TODAY + timedelta(days=1), ask=ask, log=quiet)
    shown = [line.split(" | ")[0] for line in prompts[0].splitlines() if line.count(" | ") >= 2]
    assert shown and not {history.story_key(i) for i in shown} & drafted_before


def test_an_editor_tweet_blocks_the_next_drafts(loaded):
    wh, _, _ = loaded
    d = Data(wh, None, TODAY)
    tweets.draft(wh, TODAY, data=d, log=quiet, dry_run=True)
    best = max(d.facts, key=lambda f: f.score)
    wh.append("tweets.editor", [{"run_date": day(1), "rank": 1, "candidate_date": day(0),
                                 "candidate_id": best.fact_id, "kind": best.kind, "text": "x", "length": 1,
                                 "chart": None, "evidence": "", "tokens": None, "status": "draft",
                                 "created_at": None, "posted_at": None, "tweet_id": None, "subject": best.entity}])
    chosen = tweets.draft(wh, TODAY + timedelta(days=1), log=quiet)      # noon after the editor's night
    assert best.fact_id not in {f.fact_id for f in chosen}


def test_the_editor_drops_a_third_tweet_about_the_same_subject(loaded):
    wh, _, _ = loaded
    d = Data(wh, None, TODAY)
    tweets.draft(wh, TODAY, data=d, log=quiet)
    scout.collect(wh, d, TODAY, log=quiet)
    short = editor.choose(sorted(wh.read("tweets.candidates"), key=lambda c: c["rank"]))
    by_subject = {}
    for c in short:
        by_subject.setdefault(c["subject"], []).append(c)
    subject, same = max(by_subject.items(), key=lambda kv: len(kv[1]))
    assert len(same) >= 2                                       # the fixture has such a pair
    past = [{"run_date": day(-1), "rank": 1, "candidate_date": day(-2), "candidate_id": "old", "kind": "x",
             "text": "old tweet", "length": 9, "chart": None, "evidence": "", "tokens": None, "status": "draft",
             "created_at": None, "posted_at": None, "tweet_id": None, "subject": subject}]
    wh.append("tweets.editor", past)
    answer = json.dumps([{"id": c["candidate_id"], "text": "Look.", "chart": False} for c in same[:2]])
    kept = editor.run(wh, TODAY + timedelta(days=1), ask=lambda p: (answer, 0, {}), log=quiet)
    assert sum(k["subject"] == subject for k in kept) <= history.MAX_PER_SUBJECT - 1
