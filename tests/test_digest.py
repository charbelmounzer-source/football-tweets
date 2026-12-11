"""The weekly digest: what it counts comes straight from the tables."""
from datetime import timedelta

from football import cli, digest, tweets
from conftest import NOW

TODAY = NOW.date()
quiet = lambda *_: None


def test_digest_counts_runs_drafts_and_gaps(loaded, tmp_path):
    wh, _, _ = loaded
    yesterday = TODAY - timedelta(days=1)
    tweets.draft(wh, yesterday, log=quiet)
    wh.append("core.usage", [{"run_at": f"{yesterday} 12:00:00", "command": "daily",
                              "queries": 40, "gib_billed": 1.1, "tokens": None}])
    w = digest.collect(wh, TODAY)
    assert len(w["days"]) == 7 and w["days"][-1] == yesterday.isoformat()
    drafts = [r for r in wh.read("tweets.drafts") if r["run_date"] == yesterday.isoformat()]
    assert w["per_day"][yesterday.isoformat()]["drafts"] == len(drafts) > 0
    assert w["per_day"][yesterday.isoformat()]["gib"] == 1.1
    text = digest.write(wh, TODAY, md_path=str(tmp_path / "d.md"), log=quiet)
    assert (tmp_path / "d.md").read_text(encoding="utf-8") == text
    assert "day(s) without a run" in text                 # the fixture's only run is on TODAY
    best = min(drafts, key=lambda d: d["rank"])
    assert " ".join(best["text"].split()) in text
    assert "1.10 GiB" in text and "Not running yet." in text


def test_digest_on_an_empty_week(wh):
    text = digest.render(digest.collect(wh, TODAY))
    assert "0/7 daily runs OK" in text and "No data checks this week." in text


def test_every_command_records_its_usage(tmp_path):
    db = str(tmp_path / "u.db")
    cli.main(["status", "--backend", "sqlite", "--db", db])
    from football.warehouse import SQLiteWarehouse
    rows = SQLiteWarehouse(db).read("core.usage")
    assert [r["command"] for r in rows] == ["status"] and rows[0]["gib_billed"] is None
