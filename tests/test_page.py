"""The phone page: every stored tweet of the last days is on it, escaped, with its chart."""
import json
from datetime import timedelta

from football import cli, page, tweets
from conftest import NOW

TODAY = NOW.date()
quiet = lambda *_: None
CHART = json.dumps({"type": "bars", "title": "Most goals", "subtitle": "Top 5 leagues",
                    "rows": [{"label": "A. Player", "team": "Club", "value": 12},
                             {"label": "B. Player", "team": "Club", "value": 9}]})


def editor_rows(day, texts):
    return [{"run_date": day.isoformat(), "rank": i, "candidate_date": day.isoformat(),
             "candidate_id": f"cand-{i}", "kind": "scout_bars", "text": t, "length": len(t),
             "chart": CHART if i == 1 else None, "evidence": "", "tokens": None, "status": "draft",
             "created_at": f"{day} 01:23:00", "posted_at": None, "tweet_id": None}
            for i, t in enumerate(texts, 1)]


def test_page_shows_drafts_and_editor_tweets(loaded, tmp_path):
    wh, _, _ = loaded
    tweets.draft(wh, TODAY, log=quiet)
    wh.append("tweets.editor", editor_rows(TODAY, ["Goals <b>& more</b>", "Text only"]))
    wh.append("tweets.editor", editor_rows(TODAY - timedelta(days=30), ["Too old to show"]))
    index = page.build(wh, TODAY, str(tmp_path / "site"), log=quiet)
    out = open(index, encoding="utf-8").read()
    drafts = wh.read("tweets.drafts")
    assert drafts
    for d in drafts:
        assert page.html.escape(d["text"]) in out
    assert "Goals &lt;b&gt;&amp; more&lt;/b&gt;" in out and "<b>& more" not in out
    assert "Too old to show" not in out
    assert out.count('class="share"') == 1                      # only the tweet with a chart
    pngs = list((tmp_path / "site" / "charts").glob("*.png"))
    assert len(pngs) == 1 and f"charts/{pngs[0].name}" in out
    assert (tmp_path / "site" / "icon.png").exists()
    assert "Today" in out and "AI editor · 2" in out


def test_page_on_an_empty_warehouse(wh, tmp_path):
    out = open(page.build(wh, TODAY, str(tmp_path / "s"), log=quiet), encoding="utf-8").read()
    assert "No tweets in the last days." in out


def test_page_command(tmp_path):
    db, site = str(tmp_path / "p.db"), tmp_path / "site"
    cli.main(["page", "--backend", "sqlite", "--db", db, "--out", str(site)])
    assert (site / "index.html").exists()
