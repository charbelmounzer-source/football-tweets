"""TEMPORARY probe 3 (remove before merge): the new page-based client on real FotMob data.
Read only, no BigQuery: all 5 leagues (this season + one past season), the last 2 played
matches of each, then the real `update` into a throwaway SQLite file with a small request cap.
"""

from football import config
from football.fotmob import Client
from football.model import slim_league, slim_match, validate_league, validate_match


def main():
    c = Client()
    for code in config.LEAGUES:
        for season in (2026, 2012):
            s = slim_league(c.league(code, season))
            played = [m for m in s["matches"] if m["finished"]]
            print(f"{code} {season}: {len(s['matches'])} matches, {len(played)} played, "
                  f"{len(s['table'])} table rows, problem: {validate_league(s, config.FOTMOB_IDS[code], season)}")
            if season != 2026:
                continue
            for m in played[-2:]:
                d = slim_match(c.match(m["id"]))
                row = {"match_id": m["id"], "home_team_id": m["home"]["id"],
                       "away_team_id": m["away"]["id"], "season": season}
                print(f"   match {m['id']} {m['home']['name']} {m['score']} {m['away']['name']}: "
                      f"{len(d['players'])} players, {len(d['shots'])} shots, "
                      f"{len(d['team_stats'])} team stats, problem: {validate_match(d, row)}")
    print(f"requests: {c.used}")


if __name__ == "__main__":
    main()
