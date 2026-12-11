"""Charts: every spec the scout writes can be drawn."""
import json

from football import charts, scout, tweets
from football.tweets import Data
from conftest import NOW

quiet = lambda *_: None


def test_every_scout_chart_is_drawn(loaded, tmp_path):
    wh, _, _ = loaded
    d = Data(wh, None, NOW.date())
    tweets.draft(wh, NOW.date(), data=d, log=quiet)
    found = scout.collect(wh, d, NOW.date(), log=quiet)
    with_chart = [c for c in found if c.chart]
    assert {c.chart["type"] for c in with_chart} >= {"bars", "venn", "dumbbell"}
    paths = charts.render_candidates(found, str(tmp_path / "charts"), limit=100, log=quiet)
    assert len(paths) == len(with_chart)
    for p in paths:
        with open(p, "rb") as f:
            assert f.read(8) == b"\x89PNG\r\n\x1a\n"


def test_render_takes_the_stored_json_and_skips_unknown_types(tmp_path):
    spec = {"type": "bars", "title": "Most goals", "rows": [{"label": "A", "team": "X", "value": 3.0}]}
    assert charts.render(json.dumps(spec), str(tmp_path / "a.png"))
    assert charts.render({"type": "radar"}, str(tmp_path / "b.png")) is None
