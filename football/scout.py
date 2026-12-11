"""The scout: every candidate fact of the day, for the editor to choose from.

The drafts (tweets.py) keep the best 25 facts of ten patterns, each inside one league. The scout
keeps ALL of those facts and adds new kinds, most of them across Europe's top 5 leagues:

  top5_list    the top 5 of the five leagues for one stat (goals + assists, dribbles...), as a
               ranked list; per 90 minutes too, for players with 900+ minutes
  team_list    the top 5 teams of the five leagues: form (last 6), points, goals, fewest
               conceded, xG per game
  club         a "one of one": the only player (or two) above round thresholds in 2-3 stats
               of different kinds ("10+ goals, 10+ assists and 80+ shots")
  vs_xg        goals vs xG for every top scorer of the five leagues (a dumbbell chart),
               and points vs expected points for the luckiest / unluckiest teams
  season_pace  a league's top scorer (or assister) already on a total that won the whole
               season in past years ("It's December.")

Every candidate carries its numbers (data, JSON) and, where a chart tells it better, a chart
spec (chart, JSON) that the chart engine draws. Numbers come from the warehouse only; the
editor may reword a candidate but never change a number.

Stored in tweets.candidates, one row per candidate per day (replaced when the day runs again).
"""

import json
import math
from collections import defaultdict
from datetime import datetime, timezone

from . import config
from .config import season_label
from .tweets import DT, fmt, team_season_stats

TOP5 = "Europe's top 5 leagues"
LIST_LEN = 5
PER90_MIN_MINUTES = 900

# stat: (words, format, minimum value for the leader, short label for lists)
PLAYER_METRICS = {
    "goals": ("goals", "int", 5, "G"),
    "assists": ("assists", "int", 4, "A"),
    "ga": ("goals + assists", "int", 8, "G+A"),
    "shots": ("shots", "int", 30, None),
    "xg": ("xG", "1", 4.0, None),
    "xa": ("expected assists (xA)", "1", 3.0, None),
    "key_passes": ("chances created", "int", 20, None),
    "big_chances_created": ("big chances created", "int", 6, None),
    "dribbles": ("dribbles completed", "int", 15, None),
    "tackles": ("tackles", "int", 20, None),
    "interceptions": ("interceptions", "int", 15, None),
    "recoveries": ("ball recoveries", "int", 40, None),
    "duels_won": ("duels won", "int", 50, None),
    "touches_in_box": ("touches in the opposition box", "int", 40, None),
    "goals_prevented": ("goals prevented (xGOT faced minus goals conceded)", "1", 2.0, None),
}
PER90 = ["ga", "xg", "xa", "key_passes", "dribbles", "tackles", "interceptions"]

# "one of one" clubs: stats from different groups only (goals + xG is no news)
CLUB_GROUPS = {
    "scoring": ["goals", "shots", "touches_in_box"],
    "creating": ["assists", "key_passes", "big_chances_created"],
    "carrying": ["dribbles"],
    "defending": ["tackles", "interceptions", "recoveries"],
}
CLUB_RANK = 8            # a threshold = the 8th best value, rounded down to a round number
CLUB_MIN_EACH = 5        # every threshold alone is reached by 5+ players: the mix is what is rare
CLUB_MAX = 5             # candidates of this kind per day

TEAM_METRICS = {   # stat: (words, higher is better, format)
    "form": ("points from the last 6 league matches", True, "int"),
    "ppg": ("points per game", True, "2"),
    "gpg": ("goals per game", True, "2"),
    "cpg": ("goals conceded per game", False, "2"),
    "xgpg": ("xG per game", True, "2"),
}
FORM_GAMES = 6
PACE_METRICS = {"goals": "top scorer", "assists": "top assister"}
PACE_LIST = 5            # seasons listed in a season_pace candidate


class Candidate:
    def __init__(self, kind, scope, subject, headline, data, score, candidate_id, chart=None,
                 source="scout", team=None):
        self.kind, self.scope, self.subject, self.headline = kind, scope, subject, headline
        self.data, self.score, self.candidate_id, self.chart = data, score, candidate_id, chart
        self.source, self.team = source, team


def num(v, kind):
    return fmt(v, "1") if kind == "1" else f"{v:.2f}" if kind == "2" else fmt(v, "int")


def round_down(v):
    """A round threshold at or below v: 7 -> 7, 23 -> 20, 87 -> 80, 312 -> 300."""
    if v < 20:
        return math.floor(v)
    if v < 100:
        return 5 * math.floor(v / 5)
    if v < 1000:
        return 10 * math.floor(v / 10)
    return 100 * math.floor(v / 100)


def scope_name(d):
    return TOP5 if len(d.leagues) == len(config.LEAGUES) else ", ".join(d.leagues)


def weight(d, *teams):
    """Club popularity, as for the drafts: the most popular club of the candidate counts."""
    pop = max((d.popularity(t) for t in teams if t), default=1.0)
    return 1 + 0.25 * (pop - 1)


# ------------------------------------------------------------------ players, all five leagues
def players(d):
    """Season totals per player over the selected leagues, or None while a league's season is
    not complete (a list without one league's players would be wrong)."""
    if not all(d.complete.get(lg) for lg in d.leagues):
        return None
    out = {}
    for s in d.ps:
        if s["league"] not in d.leagues or s["hole"]:
            continue                                  # a match of his team has no details
        p = out.setdefault(s["player_id"], {"player_id": s["player_id"], "missing": set(),
                                            "leagues": [], "games": 0, "minutes": 0})
        p["player"] = d.names.get(s["player"], s["player"])
        p["team"], p["team_id"], p["league"] = s["team"], s["team_id"], s["league"]   # latest
        p["leagues"].append(s["league"])
        p["keeper"] = p.get("keeper", False) or "saves" in s      # his matches have saves
        p["missing"] |= s["missing"]
        p["games"] += s["games"]
        p["minutes"] += s["minutes"]
        for k in PLAYER_METRICS:
            if k == "ga":
                continue
            if k in s:
                p[k] = p.get(k, 0) + s[k]
    for p in out.values():
        p["ga"] = p.get("goals", 0) + p.get("assists", 0)
    return list(out.values())


def values(pool, metric, per90=False):
    """{player_id: value} for the players who have the stat: keepers for goals_prevented, the
    others for every other stat (a keeper's 170 ball recoveries are no midfield story)."""
    out = {}
    for p in pool:
        if metric not in p or metric in p["missing"]:
            continue
        if p["keeper"] != (metric == "goals_prevented"):
            continue
        if per90:
            if p["minutes"] < PER90_MIN_MINUTES:
                continue
            out[p["player_id"]] = p[metric] * 90 / p["minutes"]
        else:
            out[p["player_id"]] = p[metric]
    return out


def any_missing(pool, metric):
    """The stat is not loaded for every match yet (a new column before `rebuild`)."""
    if metric in ("ga", "goals", "assists", "shots", "goals_prevented"):
        return False
    return any(metric in p["missing"] for p in pool)


def gen_top_lists(d, pool):
    out, where = [], scope_name(d)
    by_id = {p["player_id"]: p for p in pool}
    for metric, (words, kind, minimum, _label) in PLAYER_METRICS.items():
        if any_missing(pool, metric):
            continue
        for per90 in (False, True):
            if per90 and metric not in PER90:
                continue
            vals = values(pool, metric, per90)
            if len(vals) < 2 * LIST_LEN:
                continue
            ranked = sorted(vals.items(), key=lambda kv: (-kv[1], by_id[kv[0]]["player"]))
            top = ranked[:LIST_LEN]
            lead, second = top[0][1], top[1][1]
            if lead < (minimum / 30 if per90 else minimum):   # per 90: a 30-match season's worth
                continue
            vkind = "2" if per90 else kind
            rows = []
            for pid, v in top:
                p = by_id[pid]
                row = {"player": p["player"], "team": p["team"], "league": p["league"],
                       "value": num(v, vkind)}
                if metric == "ga":
                    row["breakdown"] = f"{p['goals']}G + {p['assists']}A"
                if per90:
                    row["minutes"] = p["minutes"]
                rows.append(row)
            unit = f"{words} per 90 minutes" if per90 else words
            lines = [f"{i}. {r['player']} ({r['team']}) {r['value']}"
                     + (f" ({r['breakdown']})" if "breakdown" in r else "") for i, r in enumerate(rows, 1)]
            headline = (f"Most {unit} in {where} this season"
                        + (f" ({PER90_MIN_MINUTES}+ minutes)" if per90 else "") + ": " + "; ".join(lines))
            gap = (lead - second) / lead if lead else 0
            score = (6.0 + min(gap, 0.3) * 10 + (0.5 if metric in ("goals", "assists", "ga") else 0)) \
                * weight(d, by_id[top[0][0]]["team"])
            cid = f"top5_list|{metric}|{'per90' if per90 else 'total'}|{top[0][0]}"
            out.append(Candidate(
                "top5_list", where, rows[0]["player"], headline,
                {"stat": metric, "per90": per90, "rows": rows, "players_compared": len(vals)},
                round(score, 2), cid, team=rows[0]["team"],
                chart={"type": "bars", "title": f"Most {unit}", "subtitle": f"{where}, {season_label(d.season)}",
                       "rows": [{"label": r["player"], "team": r["team"], "value": float(r["value"])}
                                for r in rows]}))
    return out


def gen_clubs(d, pool):
    where = scope_name(d)
    thresholds, sets = {}, {}
    for group in CLUB_GROUPS.values():
        for metric in group:
            if any_missing(pool, metric):
                continue
            vals = values(pool, metric)
            if len(vals) < CLUB_RANK:
                continue
            t = round_down(sorted(vals.values(), reverse=True)[CLUB_RANK - 1])
            if t < max(3, PLAYER_METRICS[metric][2] // 2):
                continue
            members = {pid for pid, v in vals.items() if v >= t}
            if len(members) >= CLUB_MIN_EACH:
                thresholds[metric], sets[metric] = t, members
    group_of = {m: g for g, ms in CLUB_GROUPS.items() for m in ms}
    found = {}
    order = [m for ms in CLUB_GROUPS.values() for m in ms]          # goals before dribbles...
    metrics = sorted(thresholds, key=order.index)
    combos = [(a, b) for i, a in enumerate(metrics) for b in metrics[i + 1:]]
    combos += [(a, b, c) for a, b in combos for c in metrics if order.index(c) > order.index(b)]
    for combo in combos:
        if len({group_of[m] for m in combo}) < len(combo):
            continue                                  # two stats of the same kind
        members = set.intersection(*(sets[m] for m in combo))
        if not 1 <= len(members) <= 2:
            continue
        key = frozenset(members)
        rarity = (len(combo), min(len(sets[m]) for m in combo))   # 3 stats, each common alone
        if key not in found or rarity > found[key][0]:
            found[key] = (rarity, combo, members)
    by_id = {p["player_id"]: p for p in pool}
    out = []
    for _rarity, combo, members in found.values():
        names = sorted(by_id[pid]["player"] for pid in members)
        teams = [by_id[pid]["team"] for pid in members]
        what = ", ".join(f"{thresholds[m]}+ {PLAYER_METRICS[m][0]}" for m in combo[:-1]) \
            + f" and {thresholds[combo[-1]]}+ {PLAYER_METRICS[combo[-1]][0]}"
        who = names[0] if len(names) == 1 else f"{names[0]} and {names[1]}"
        verb = "is the only player" if len(names) == 1 else "are the only players"
        headline = f"{who} {verb} in {where} with {what} this season."
        sets_out = [{"stat": m, "threshold": thresholds[m], "label": f"{thresholds[m]}+ {PLAYER_METRICS[m][0]}",
                     "members": sorted(by_id[pid]["player"] for pid in sets[m])} for m in combo]
        score = (9.0 if len(names) == 1 else 7.5) + 0.5 * (len(combo) == 3)
        out.append(Candidate(
            "club", where, who, headline,
            {"stats": list(combo), "thresholds": {m: thresholds[m] for m in combo},
             "members": [{"player": by_id[pid]["player"], "team": by_id[pid]["team"],
                          **{m: by_id[pid][m] for m in combo}} for pid in sorted(members)],
             "reached_each": {m: len(sets[m]) for m in combo}},
            round(score * weight(d, *teams), 2),
            f"club|{'+'.join(combo)}|{'+'.join(str(p) for p in sorted(members))}",
            team=teams[0],
            chart={"type": "venn", "title": f"{where}, {season_label(d.season)}", "sets": sets_out,
                   "highlight": names}))
    out.sort(key=lambda c: -c.score)
    return out[:CLUB_MAX]


def gen_goals_vs_xg(d, pool):
    where = scope_name(d)
    out = []
    vals = {p["player_id"]: p for p in pool if "xg" in p and "xg" not in p["missing"]}
    goals = sorted((p["goals"] for p in vals.values()), reverse=True)
    if len(goals) >= 10:
        cut = max(5, round_down(goals[9]))
        rows = sorted(({"player": p["player"], "team": p["team"], "league": p["league"],
                        "goals": p["goals"], "xg": round(p["xg"], 1), "gap": round(p["goals"] - p["xg"], 1)}
                       for p in vals.values() if p["goals"] >= cut), key=lambda r: -r["gap"])
        if len(rows) >= 5:
            top, low = rows[0], rows[-1]
            headline = (f"Goals vs xG for the {len(rows)} players with {cut}+ goals in {where}: "
                        f"{top['player']} {top['goals']} from {top['xg']} xG ({top['gap']:+.1f}), the biggest "
                        f"gap; {low['player']} {low['goals']} from {low['xg']} xG ({low['gap']:+.1f}), the smallest.")
            score = (6.5 + min(top["gap"], 8) / 2) * weight(d, top["team"])
            out.append(Candidate(
                "vs_xg", where, top["player"], headline, {"min_goals": cut, "rows": rows},
                round(score, 2), f"vs_xg|players|{cut}|{top['player']}", team=top["team"],
                chart={"type": "dumbbell", "title": f"Goals vs xG, players with {cut}+ goals",
                       "subtitle": f"{where}, {season_label(d.season)}",
                       "rows": [{"label": r["player"], "team": r["team"], "a": r["xg"], "b": r["goals"],
                                 "a_label": "xG", "b_label": "goals"} for r in rows]}))
    # teams: points vs expected points (FotMob's season figures), all five leagues
    teams = []
    for lg in d.leagues:
        stats, names = team_season_stats(d, lg)
        for tid, s in stats.items():
            if "xpts" in s:
                teams.append({"team": names[tid], "league": lg, "points": int(s["points"]),
                              "xpts": round(s["xpts"], 1), "gap": round(s["points"] - s["xpts"], 1),
                              "games": int(s["games"])})
    if len(teams) >= 40:
        teams.sort(key=lambda r: -r["gap"])
        rows = teams[:5] + teams[-5:]
        lucky, unlucky = teams[0], teams[-1]
        headline = (f"Points vs expected points in {where}: {lucky['team']} {lucky['points']} from "
                    f"{lucky['xpts']} xPts ({lucky['gap']:+.1f}), the luckiest; {unlucky['team']} "
                    f"{unlucky['points']} from {unlucky['xpts']} xPts ({unlucky['gap']:+.1f}), the unluckiest.")
        score = (6.0 + min(max(lucky["gap"], -unlucky["gap"]), 10) / 2.5) * weight(d, lucky["team"], unlucky["team"])
        out.append(Candidate(
            "vs_xg", where, f"{lucky['team']} / {unlucky['team']}", headline, {"rows": rows, "teams_compared": len(teams)},
            round(score, 2), f"vs_xg|teams|{lucky['team']}|{unlucky['team']}", team=lucky["team"],
            chart={"type": "dumbbell", "title": "Points vs expected points: the 5 luckiest and unluckiest",
                   "subtitle": f"{where}, {season_label(d.season)}",
                   "rows": [{"label": r["team"], "team": r["team"], "a": r["xpts"], "b": r["points"],
                             "a_label": "xPts", "b_label": "points"} for r in rows]}))
    return out


# ------------------------------------------------------------------ teams, all five leagues
def gen_team_lists(d):
    where = scope_name(d)
    teams = []
    for lg in d.leagues:
        stats, names = team_season_stats(d, lg)
        for tid, s in stats.items():
            rows = [r for r in d.team_seq[(lg, tid)] if r["season"] == d.season]
            if len(rows) < FORM_GAMES:
                continue
            last = rows[-FORM_GAMES:]
            t = {"team": names[tid], "league": lg, "games": int(s["games"]),
                 "form": sum(r["points"] for r in last), "form_run": "".join(r["result"] for r in last),
                 "ppg": s["points"] / s["games"], "gpg": s["goals"] / s["games"],
                 "cpg": s["conceded"] / s["games"], "points": int(s["points"]),
                 "goals": int(s["goals"]), "conceded": int(s["conceded"])}
            if "xg" in s:
                t["xgpg"] = s["xg"] / s["games"]
            teams.append(t)
    out = []
    if len(teams) < 4 * LIST_LEN:
        return out
    for metric, (words, hib, kind) in TEAM_METRICS.items():
        pool = [t for t in teams if metric in t]
        if len(pool) < len(teams):
            continue                                  # FotMob's season xG missing for a team
        ranked = sorted(pool, key=lambda t: ((-t[metric]) if hib else t[metric], t["team"]))
        top = ranked[:LIST_LEN]
        rows = []
        for t in top:
            row = {"team": t["team"], "league": t["league"], "value": num(t[metric], kind), "games": t["games"]}
            if metric == "form":
                row["run"] = t["form_run"]
            elif metric == "ppg":
                row["total"] = f"{t['points']} points"
            elif metric == "gpg":
                row["total"] = f"{t['goals']} goals"
            elif metric == "cpg":
                row["total"] = f"{t['conceded']} conceded"
            rows.append(row)
        best = "Fewest" if not hib else "Best" if metric == "form" else "Most"
        label = "goals conceded per game" if metric == "cpg" else words
        lines = [f"{i}. {r['team']} {r['value']}" + (f" ({r['run']})" if "run" in r else f" ({r['total']})" if "total" in r else "")
                 for i, r in enumerate(rows, 1)]
        headline = f"{best} {label} in {where}: " + "; ".join(lines)
        lead, second = top[0][metric], top[1][metric]
        gap = abs(lead - second) / max(abs(lead), 1e-9)
        score = (5.5 + min(gap, 0.3) * 10 + (1 if metric == "form" and top[0]["form"] == 3 * FORM_GAMES else 0)) \
            * weight(d, top[0]["team"])
        out.append(Candidate(
            "team_list", where, top[0]["team"], headline, {"stat": metric, "rows": rows,
                                                           "teams_compared": len(pool)},
            round(score, 2), f"team_list|{metric}|{top[0]['team']}", team=top[0]["team"],
            chart={"type": "bars", "title": f"{best} {label}", "subtitle": f"{where}, {season_label(d.season)}",
                   "rows": [{"label": r["team"], "team": r["team"], "value": float(r["value"])} for r in rows]}))
    return out


# ------------------------------------------------------------------ "It's December."
def gen_season_pace(d):
    """A league's current leader is already on a total that was enough to finish top in past
    seasons. Past seasons count only when complete and every goal (assist) is known."""
    if not d.history_complete:
        return []
    league_of = {(r["team_id"], r["season"]): r["league"] for r in d.tm}
    holed = {(league_of[h], h[1]) for h in d.holes if h in league_of}
    played = defaultdict(int)                          # (league, season) -> matches
    for r in d.tm:
        played[(r["league"], r["season"])] += 1
    out = []
    for lg in d.leagues:
        if not d.complete.get(lg):
            continue
        cur = [s for s in d.ps if s["league"] == lg and not s["hole"]]
        for metric, title in PACE_METRICS.items():
            first = config.PLAYER_STATS_FROM if metric == "assists" else d.first_season.get(lg, 0)
            totals, unknown, name_of = defaultdict(int), set(), {}
            for p in d.all_player_matches():
                if p["league"] != lg or p["season"] >= d.season or p["season"] < first:
                    continue
                if p[metric] is None:
                    unknown.add(p["season"])
                else:
                    totals[(p["season"], p["player_id"])] += p[metric]
                    name_of[p["player_id"]] = d.names.get(p["player"], p["player"])
            winners = {}
            for (season, pid), v in totals.items():
                name = name_of[pid]
                if season in unknown or (lg, season) in holed or (lg, season) in config.SHORT_SEASONS:
                    continue
                best = winners.get(season)
                if best is None or v > best[0]:
                    winners[season] = (v, [name])
                elif v == best[0]:
                    best[1].append(name)
            if len(winners) < 3 or not cur:
                continue
            leader = max(cur, key=lambda s: (s[metric], -s["games"]))
            v = leader[metric]
            beaten = sorted(s for s, (w, _n) in winners.items() if w <= v)
            if not beaten:
                continue
            teams_n = len({r["team_id"] for r in d.tm if r["league"] == lg and r["season"] == d.season})
            matches_now = len([r for r in d.team_seq[(lg, leader["team_id"])] if r["season"] == d.season])
            season_len = 2 * (teams_n - 1)
            name = d.names.get(leader["player"], leader["player"])
            recent = sorted(winners, reverse=True)[:PACE_LIST]
            listing = [{"season": season_label(s), "player": " & ".join(winners[s][1]), "value": winners[s][0]}
                       for s in recent]
            headline = (f"{name} already has {v} {lg} {metric} after {matches_now} of {season_len} matches. "
                        f"The league's {title} finished on {v} or fewer in {len(beaten)} of the "
                        f"{len(winners)} complete seasons since {season_label(min(winners))} "
                        f"({', '.join(season_label(s) for s in beaten)}).")
            share = len(beaten) / len(winners)
            score = (6.5 + 4 * share + (1 if matches_now <= season_len / 2 else 0)) * weight(d, leader["team"])
            out.append(Candidate(
                "season_pace", lg, name, headline,
                {"stat": metric, "value": v, "matches": matches_now, "season_matches": season_len,
                 "past_winners": [{"season": season_label(s), "player": " & ".join(n), "value": w}
                                  for s, (w, n) in sorted(winners.items())],
                 "seasons_with_winner_on_this_or_less": [season_label(s) for s in beaten],
                 "list_for_tweet": [{"season": season_label(d.season), "player": name, "value": v}] + listing},
                round(score, 2), f"season_pace|{lg}|{metric}|{leader['player_id']}|{v}", team=leader["team"]))
    return out


GENERATORS = [gen_top_lists, gen_clubs, gen_goals_vs_xg]   # need the player pool
TEAM_GENERATORS = [gen_team_lists, gen_season_pace]


def from_patterns(d):
    """Every fact the ten draft patterns found today (not only the 25 drafted)."""
    return [Candidate(f.kind, f.league, f.entity, f.final, f.evidence, f.score, f.fact_id,
                      source="pattern", team=f.team) for f in getattr(d, "facts", [])]


def collect(wh, d, today, md_path=None, dry_run=False, log=print):
    """All candidates of the day, best first; stored in tweets.candidates (not with dry_run)."""
    pool = players(d)
    found = from_patterns(d)
    if pool is None:
        log("Scout: player lists are off - some league's season still lacks match details.")
    else:
        for gen in GENERATORS:
            found += gen(d, pool)
    for gen in TEAM_GENERATORS:
        found += gen(d)
    found.sort(key=lambda c: (-c.score, c.candidate_id))
    stamp = today.isoformat()
    created = datetime.now(timezone.utc).strftime(DT)
    if not dry_run:
        wh.replace("tweets.candidates", [{
            "run_date": stamp, "rank": i, "score": c.score, "source": c.source, "kind": c.kind,
            "scope": c.scope, "subject": c.subject, "team": c.team, "headline": c.headline,
            "data": json.dumps(c.data, ensure_ascii=False, default=str),
            "chart": json.dumps(c.chart, ensure_ascii=False) if c.chart else None,
            "candidate_id": c.candidate_id, "created_at": created}
            for i, c in enumerate(found, 1)], {"run_date": stamp})
    by_kind = defaultdict(int)
    for c in found:
        by_kind[c.kind if c.source == "scout" else "pattern"] += 1
    log(f"Scout: {len(found)} candidates (" + ", ".join(f"{k} {v}" for k, v in sorted(by_kind.items())) + ")"
        + (" - dry run, nothing stored" if dry_run else ""))
    if md_path:
        own = [c for c in found if c.source == "scout"]
        with open(md_path, "w", encoding="utf-8") as out:
            out.write(f"\n# Scout - {stamp}\n\n{len(own)} new candidates (cross-league lists, "
                      f"one-of-one clubs, goals vs xG, season pace), best first; plus "
                      f"{len(found) - len(own)} facts of the draft patterns, all stored in "
                      f"tweets.candidates for the editor.\n")
            for i, c in enumerate(own, 1):
                out.write(f"\n{i}. **{c.kind}** · score {c.score}"
                          + (f" · chart: {c.chart['type']}" if c.chart else "") + f"\n   {c.headline}\n")
    return found
