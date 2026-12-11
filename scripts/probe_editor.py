"""Read-only: one real editor run on the real candidates, dry run (nothing written)."""
import json
from datetime import date
from football import editor
from football.warehouse import BigQueryWarehouse

wh = BigQueryWarehouse()
real_read = wh.read
wh.read = lambda t, c=None, w=None: [] if t == "tweets.editor" else real_read(t, c, w)
raw = {}

def ask(text):
    answer, tokens, res = editor.ask_claude(text)
    raw.update(res)
    return answer, tokens, res

editor.run(wh, date.today(), md_path="editor.md", charts_dir="editor_charts", dry_run=True, ask=ask)
print("@@@ EDITOR MD"); print(open("editor.md", encoding="utf-8").read()); print("@@@ END")
print("RAW", json.dumps({k: v for k, v in raw.items() if k != "result"}, default=str))
print("ANSWER", raw.get("result"))
print(wh.usage())
