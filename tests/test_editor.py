"""The AI editor: Claude is replaced by a fake; what matters is what Python lets through."""
import json
from datetime import timedelta

from football import editor, scout, tweets
from football.tweets import Data
from conftest import NOW

TODAY = NOW.date()
quiet = lambda *_: None


def with_candidates(wh):
    d = Data(wh, None, TODAY)
    tweets.draft(wh, TODAY, data=d, log=quiet)
    scout.collect(wh, d, TODAY, log=quiet)
    return sorted(wh.read("tweets.candidates"), key=lambda c: c["rank"])


def fake(answer, tokens=12345):
    calls = []

    def ask(prompt):
        calls.append(prompt)
        return answer, tokens, {}
    ask.calls = calls
    return ask


def test_numbers_are_normalised():
    assert editor.numbers("21 goals from 15.5 xG (+5.5), 1,50 per game, 21.0") == {"21", "15.5", "5.5", "1.5"}


def test_only_checked_tweets_are_stored(loaded, tmp_path):
    wh, _, _ = loaded
    cands = editor.choose(with_candidates(wh))                       # what Claude is shown
    chart_cand = next(c for c in cands if c["chart"])
    plain = next(c for c in cands if not c["chart"])
    n = sorted(editor.numbers(chart_cand["headline"]) - editor.ALWAYS_OK, key=float)[-1]
    answer = "```json\n" + json.dumps([
        {"id": chart_cand["candidate_id"], "text": f"One of one. {n}", "chart": True},
        {"id": plain["candidate_id"], "text": "Wow: 987654 of them", "chart": True},   # invented number
        {"id": "nope", "text": "Hello", "chart": False},                                  # unknown id
        {"id": chart_cand["candidate_id"], "text": "Again", "chart": False},              # twice
    ]) + "\n```"
    ask = fake(answer)
    kept = editor.run(wh, TODAY, md_path=str(tmp_path / "e.md"), charts_dir=str(tmp_path / "c"),
                      ask=ask, log=quiet)
    assert [k["candidate_id"] for k in kept] == [chart_cand["candidate_id"]]
    rows = wh.read("tweets.editor")
    assert len(rows) == 1 and rows[0]["tokens"] == 12345 and rows[0]["chart"]
    assert wh.tokens == 12345
    assert len(list((tmp_path / "c").iterdir())) == 1
    md = (tmp_path / "e.md").read_text(encoding="utf-8")
    assert "987654" in md and "numbers not in the evidence" in md
    assert len(ask.calls[0]) < 20000                                           # a lean prompt


def test_a_candidate_told_recently_is_not_offered_again(loaded):
    wh, _, _ = loaded
    cands = with_candidates(wh)
    first = cands[0]
    editor.run(wh, TODAY, ask=fake(json.dumps([{"id": first["candidate_id"], "text": "Look.", "chart": False}])),
               log=quiet)
    ask = fake("[]")
    editor.run(wh, TODAY + timedelta(days=1), ask=ask, log=quiet)          # the next night
    assert first["candidate_id"] + " |" not in ask.calls[0]
    assert "Look." in ask.calls[0]                                              # shown as a recent tweet


def test_dry_run_stores_nothing_and_no_candidates_means_no_call(loaded, wh):
    lw, _, _ = loaded
    cands = with_candidates(lw)
    editor.run(lw, TODAY, dry_run=True, ask=fake(json.dumps([{"id": cands[0]["candidate_id"], "text": "x"}])),
               log=quiet)
    assert lw.read("tweets.editor") == []
    ask = fake("[]")
    assert editor.run(wh, TODAY, ask=ask, log=quiet) == [] and ask.calls == []


def test_choose_caps_each_kind_and_keeps_room_for_the_scout():
    cands = [{"rank": i, "kind": "streak", "source": "pattern", "candidate_id": f"s{i}"} for i in range(20)] + \
            [{"rank": 100 + i, "kind": "club", "source": "scout", "candidate_id": f"c{i}"} for i in range(3)]
    short = editor.choose(cands)
    assert sum(c["kind"] == "streak" for c in short) == editor.MAX_PER_KIND
    assert sum(c["kind"] == "club" for c in short) == 3
