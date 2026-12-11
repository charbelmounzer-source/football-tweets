"""Read-only: one real editor run on the real candidates, dry run (nothing written)."""
import json
from datetime import date
from football import editor
from football.warehouse import BigQueryWarehouse

from football import scout, tweets

wh = BigQueryWarehouse()
today = date.today()
d = tweets.Data(wh, None, today)
tweets.draft(wh, today, dry_run=True, data=d, log=lambda *_: None)
found = scout.collect(wh, d, today, dry_run=True)
rows = [{"run_date": today.isoformat(), "rank": i, "score": c.score, "source": c.source, "kind": c.kind,
         "headline": c.headline, "data": json.dumps(c.data, ensure_ascii=False, default=str),
         "chart": json.dumps(c.chart, ensure_ascii=False) if c.chart else None,
         "candidate_id": c.candidate_id} for i, c in enumerate(found, 1)]
real_read = wh.read
def read(t, c=None, w=None):
    if t == "tweets.editor":
        return []
    if t == "tweets.candidates":
        return rows
    return real_read(t, c, w)
wh.read = read
raw = {}

def ask(text):
    answer, tokens, res = editor.ask_claude(text)
    raw.update(res)
    return answer, tokens, res

editor.run(wh, today, md_path="editor.md", charts_dir="editor_charts", dry_run=True, ask=ask)
print("@@@ EDITOR MD"); print(open("editor.md", encoding="utf-8").read()); print("@@@ END")
print("RAW", json.dumps({k: v for k, v in raw.items() if k != "result"}, default=str))
print("ANSWER", raw.get("result"))
print(wh.usage())
