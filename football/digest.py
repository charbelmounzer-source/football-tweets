"""The week in review: one markdown page on the last 7 days, for the owner's Monday email.

Runs, data checks, drafts, the scout's candidates and what it all cost. Reads only small
tables (runs, checks, usage) and one week of drafts and candidates: a few MiB of BigQuery.
"""

from collections import Counter, defaultdict
from datetime import timedelta

DAYS = 7


def _day(dt):
    return (dt or "")[:10]


def _gib(x):
    return "-" if x is None else f"{x:.2f}"


def collect(wh, today):
    """-> dict with everything the page shows, for the 7 days before `today`."""
    days = [(today - timedelta(days=i)).isoformat() for i in range(DAYS, 0, -1)]
    since, until = days[0], today.isoformat()
    in_week = {"run_at": (">=", since + " 00:00:00")}
    runs = [r for r in wh.read("core.runs", None, in_week) if _day(r["run_at"]) < until]
    usage = [r for r in wh.read("core.usage", None, in_week) if _day(r["run_at"]) < until]
    checks = [r for r in wh.read("core.quality_checks", None, in_week) if _day(r["run_at"]) < until]
    drafts = [r for r in wh.read("tweets.drafts", ["run_date", "rank", "type", "text"],
                                 {"run_date": (">=", since)}) if r["run_date"] < until]
    edits = [r for r in wh.read("tweets.editor", ["run_date", "rank", "text"], {"run_date": (">=", since)})
             if r["run_date"] < until]
    cands = [r for r in wh.read("tweets.candidates", ["run_date", "rank", "source", "kind", "headline"],
                                {"run_date": (">=", since)}) if r["run_date"] < until]

    per_day = {d: {"runs": [], "drafts": 0, "pattern": 0, "scout": 0, "gib": None, "tokens": None}
               for d in days}
    for r in runs:
        if r["command"] in ("daily", "update"):
            per_day[_day(r["run_at"])]["runs"].append(r)
    for r in drafts:
        per_day[r["run_date"]]["drafts"] += 1
    for r in cands:
        per_day[r["run_date"]][r["source"]] = per_day[r["run_date"]].get(r["source"], 0) + 1
    for r in usage:
        p = per_day[_day(r["run_at"])]
        for key, col in (("gib", "gib_billed"), ("tokens", "tokens")):
            if r[col] is not None:
                p[key] = (p[key] or 0) + r[col]

    last_check = max((r["run_at"] for r in checks), default=None)
    problems = [r for r in checks if r["run_at"] == last_check and r["status"] != "ok"]
    best_draft = {r["run_date"]: r for r in sorted(drafts, key=lambda r: r["rank"], reverse=True)}
    best_scout = {r["run_date"]: r for r in sorted((c for c in cands if c["source"] == "scout"),
                                                   key=lambda r: r["rank"], reverse=True)}
    return {"days": days, "per_day": per_day, "problems": problems, "last_check": last_check,
            "draft_types": Counter(r["type"] for r in drafts),
            "scout_kinds": Counter(c["kind"] for c in cands if c["source"] == "scout"),
            "best_draft": best_draft, "best_scout": best_scout,
            "usage_known": bool(usage), "editor": [r for r in usage if r["command"] == "editor"],
            "editor_tweets": sorted(edits, key=lambda r: (r["run_date"], r["rank"]))}


def _run_cell(rs):
    if not rs:
        return "**no run**"
    bad = [r for r in rs if r["status"] != "ok"]
    return "errors" if bad else "ok"


def render(w):
    days, per = w["days"], w["per_day"]
    ran = sum(1 for d in days if per[d]["runs"])
    clean = sum(1 for d in days if per[d]["runs"] and _run_cell(per[d]["runs"]) == "ok")
    drafts = sum(per[d]["drafts"] for d in days)
    cands = sum(per[d]["pattern"] + per[d]["scout"] for d in days)
    gib = sum(per[d]["gib"] or 0 for d in days)
    out = [f"Week {days[0]} to {days[-1]}", "",
           f"**{clean}/{len(days)} daily runs OK** · {drafts} drafts · {cands} candidate facts"
           + (f" · {gib:.2f} GiB of BigQuery (quota 20.48 GiB a day)" if w["usage_known"] else ""),
           ""]
    if ran < len(days):
        out += [f"⚠️ {len(days) - ran} day(s) without a run. GitHub may have paused the schedule "
                "(it does after 60 days without repository activity): Actions tab → Daily update.", ""]
    errors = [r for r in w["problems"] if r["status"] == "error"]
    warns = [r for r in w["problems"] if r["status"] != "error"]
    line = lambda r: f"- {r['check_id']}: {r['description']} ({r['row_count']} rows)"
    if not w["last_check"]:
        out += ["No data checks this week.", ""]
    elif errors:
        out += [f"⚠️ Data check errors in the last run ({w['last_check']}): no drafts until fixed.", ""]
        out += [line(r) for r in errors] + [""]
    else:
        out += ["Data checks of the last run: no errors.", ""]
    if warns:
        out += ["Warnings (known ones come back every week):", ""] + [line(r) for r in warns] + [""]

    out += ["## Day by day", "",
            "| Day | Run | New matches | Corrected | Requests | Minutes | Drafts | Candidates (pattern + scout) | BigQuery GiB |",
            "|---|---|---|---|---|---|---|---|---|"]
    for d in days:
        p, rs = per[d], per[d]["runs"]
        tot = lambda k: sum(r[k] or 0 for r in rs)
        out.append(f"| {d} | {_run_cell(rs)} | {tot('matches_new')} | {tot('matches_refreshed')} | "
                   f"{tot('requests')} | {tot('seconds') / 60:.0f} | {p['drafts']} | "
                   f"{p['pattern'] + p['scout']} ({p['pattern']} + {p['scout']}) | {_gib(p['gib'])} |")
    if not w["usage_known"]:
        out += ["", "_BigQuery GiB per day is recorded from now on (table core.usage)._"]

    out += ["", "## Drafts by pattern", ""]
    out += [", ".join(f"{k} {n}" for k, n in w["draft_types"].most_common()) or "none", ""]
    out += ["## Top draft of each day", ""]
    out += [f"- **{d}**: {' '.join(w['best_draft'][d]['text'].split())}" for d in days if d in w["best_draft"]] or ["none"]
    out += ["", "## Scout: new kinds of facts", ""]
    if w["scout_kinds"]:
        out += [", ".join(f"{k} {n}" for k, n in w["scout_kinds"].most_common()), "", "Best of each day:", ""]
        out += [f"- **{d}**: {w['best_scout'][d]['headline']}" for d in days if d in w["best_scout"]]
    else:
        out.append("none")

    out += ["", "## AI editor", ""]
    if w["editor"]:
        tokens = [r["tokens"] for r in w["editor"] if r["tokens"]]
        out.append(f"{len(w['editor'])} run(s), {len(w['editor_tweets'])} tweets kept, "
                   f"{sum(tokens):,} Claude tokens in total"
                   + (f" ({min(tokens):,} to {max(tokens):,} a night)" if tokens else "") + ". "
                   "Your share of the plan's limits: claude.ai → Settings → Usage.")
        out += [""] + [f"- **{r['run_date']}**: {' '.join(r['text'].split())}" for r in w["editor_tweets"]]
    else:
        out.append("Not running yet.")
    return "\n".join(out) + "\n"


def write(wh, today, md_path=None, log=print):
    text = render(collect(wh, today))
    if md_path:
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(text)
    log(text)
    return text
