"""The scout: candidates beyond the drafts, every number checked against the warehouse."""
import json

from football import scout, tweets
from football.tweets import Data
from conftest import NOW

TODAY = NOW.date()
quiet = lambda *_: None


def run(wh, dry_run=False):
    d = Data(wh, None, TODAY)
    tweets.draft(wh, TODAY, data=d, log=quiet, dry_run=dry_run)
    return d, scout.collect(wh, d, TODAY, dry_run=dry_run, log=quiet)


def season_totals(wh):
    """Goals, assists, dribbles... per player over the five leagues, straight from player_matches."""
    out = {}
    rows = [p for p in wh.read("core.player_matches", None, {"season": 2026}) if (p["date"] or "9") <= TODAY.isoformat()]
    keepers = {p["player"] for p in rows if p["saves"] is not None}
    for p in rows:
        if p["player"] in keepers:
            continue                                    # keepers only in goals prevented
        t = out.setdefault(p["player"], {"minutes": 0})
        t["minutes"] += p["minutes"] or 0
        for k in ("goals", "assists", "shots", "dribbles", "tackles", "interceptions", "key_passes",
                  "big_chances_created", "recoveries", "touches_in_box", "xg"):
            t[k] = t.get(k, 0) + (p[k] or 0)
    return out


def test_candidates_are_stored_with_every_kind(loaded):
    wh, _, _ = loaded
    d, found = run(wh)
    rows = wh.read("tweets.candidates")
    assert len(rows) == len(found) and [r["rank"] for r in rows] == list(range(1, len(rows) + 1))
    kinds = {r["kind"] for r in rows if r["source"] == "scout"}
    assert {"top5_list", "team_list", "club", "vs_xg"} <= kinds
    assert {r["source"] for r in rows} == {"pattern", "scout"}
    assert len([r for r in rows if r["source"] == "pattern"]) == len(d.facts)   # all facts, not 25
    for r in rows:
        json.loads(r["data"])
        if r["chart"]:
            assert json.loads(r["chart"])["type"] in ("bars", "venn", "dumbbell")
    run(wh)                                            # same day again: replaced, not added
    assert len(wh.read("tweets.candidates")) == len(rows)


def test_dry_run_stores_nothing(loaded):
    wh, _, _ = loaded
    _, found = run(wh, dry_run=True)
    assert found and not wh.read("tweets.candidates")


def test_top_lists_are_true(loaded):
    wh, _, _ = loaded
    _, found = run(wh, dry_run=True)
    totals = season_totals(wh)
    lists = [c for c in found if c.kind == "top5_list" and not c.data["per90"]]
    assert lists
    for c in lists:
        stat = c.data["stat"]
        value = (lambda t: t["goals"] + t["assists"]) if stat == "ga" else (lambda t: t.get(stat, 0))
        ranked = sorted((value(t) for t in totals.values()), reverse=True)
        shown = [float(r["value"]) for r in c.data["rows"]]
        assert shown == sorted(shown, reverse=True)
        for r in c.data["rows"]:
            assert abs(value(totals[r["player"]]) - float(r["value"])) < 0.051, (c.headline, r)
        assert abs(shown[0] - ranked[0]) < 0.051            # nobody above the leader
    per90 = [c for c in found if c.kind == "top5_list" and c.data["per90"]]
    assert per90 and all(r["minutes"] >= scout.PER90_MIN_MINUTES for c in per90 for r in c.data["rows"])


def test_one_of_one_clubs_are_exact(loaded):
    wh, _, _ = loaded
    _, found = run(wh, dry_run=True)
    totals = season_totals(wh)
    clubs = [c for c in found if c.kind == "club"]
    assert clubs and len(clubs) <= scout.CLUB_MAX
    for c in clubs:
        th = c.data["thresholds"]
        members = {n for n, t in totals.items() if all(t.get(m, 0) >= v for m, v in th.items())}
        assert members == {m["player"] for m in c.data["members"]}, c.headline
        assert 1 <= len(members) <= 2
        for m, v in th.items():                         # each threshold alone is common
            assert sum(1 for t in totals.values() if t.get(m, 0) >= v) >= scout.CLUB_MIN_EACH
        groups = [next(g for g, ms in scout.CLUB_GROUPS.items() if m in ms) for m in th]
        assert len(set(groups)) == len(groups)          # never two stats of the same kind


def test_goals_vs_xg_is_true(loaded):
    wh, _, _ = loaded
    _, found = run(wh, dry_run=True)
    totals = season_totals(wh)
    c = next(c for c in found if c.candidate_id.startswith("vs_xg|players"))
    cut = c.data["min_goals"]
    assert {r["player"] for r in c.data["rows"]} == {n for n, t in totals.items()
                                                     if t["goals"] >= cut}
    for r in c.data["rows"]:
        assert r["goals"] == totals[r["player"]]["goals"] and abs(r["xg"] - totals[r["player"]]["xg"]) < 0.051


def test_team_form_is_true(loaded):
    wh, _, _ = loaded
    d, found = run(wh, dry_run=True)
    c = next(c for c in found if c.kind == "team_list" and c.data["stat"] == "form")
    for r in c.data["rows"]:
        tid = next(t for (lg, t), rows in d.team_seq.items() if rows[-1]["team"] == r["team"])
        last = [x for x in d.team_seq[(r["league"], tid)] if x["season"] == d.season][-scout.FORM_GAMES:]
        assert int(r["value"]) == sum(x["points"] for x in last) and r["run"] == "".join(x["result"] for x in last)


def test_round_down():
    assert [scout.round_down(v) for v in (7, 7.9, 23, 87, 312)] == [7, 7, 20, 85, 310]


def test_season_pace(loaded):
    """A leader already on a past winning total; seasons with an unknown goal are left out."""
    wh, _, _ = loaded
    d = Data(wh, None, TODAY)
    d.facts = []
    lg = "Premier League"
    winners = {}
    for p in d.all_player_matches():
        if p["league"] == lg and p["season"] < d.season:
            winners.setdefault(p["season"], {}).setdefault(p["player_id"], 0)
            winners[p["season"]][p["player_id"]] += p["goals"] or 0
    lowest = min(max(v.values()) for v in winners.values())
    leader = max((s for s in d.ps if s["league"] == lg), key=lambda s: s["goals"])
    leader["goals"] = lowest                            # as if he were on the lowest winning total
    found = [c for c in scout.gen_season_pace(d) if c.scope == lg and c.data["stat"] == "goals"]
    assert found and found[0].data["value"] == lowest
    assert found[0].data["seasons_with_winner_on_this_or_less"]
    # a past goal unknown (NULL): that season is no longer counted
    d._all_pm = [dict(p, goals=None) if p["league"] == lg and p["season"] == d.season - 1 else p
                 for p in d.all_player_matches()]
    again = [c for c in scout.gen_season_pace(d) if c.scope == lg and c.data["stat"] == "goals"]
    assert all(w["season"] != tweets.season_label(d.season - 1) for c in again for w in c.data["past_winners"])
