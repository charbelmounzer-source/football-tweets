"""TEMPORARY probe (read-only): what the new repeat rules change on real data. Stores nothing."""
import os, sys
from collections import Counter
from datetime import date, timedelta
sys.path.insert(0, os.getcwd())
from football import editor, history, tweets
from football.warehouse import BigQueryWarehouse

wh = BigQueryWarehouse(os.environ.get("BQ_PROJECT"))       # no ensure(), no usage row
_read = wh.read
def read(table, columns=None, where=None):                # the real table has no `subject` yet
    if table == "tweets.editor" and columns and "subject" in columns:
        rows = _read(table, [c for c in columns if c != "subject"], where)
        return [dict(r, subject=None) for r in rows]
    return _read(table, columns, where)
wh.read = read

today = date.today()
stored = [r for r in wh.read("tweets.drafts", ["run_date", "fact_id", "entity", "text", "rank"],
                              {"run_date": (">=", (today - timedelta(days=14)).isoformat())})]
days = sorted({r["run_date"] for r in stored})
print("draft days:", days)
last = days[-1]
print(f"\n=== drafts of {last} again with the new rules (dry run) ===")
new = tweets.draft(wh, date.fromisoformat(last), dry_run=True, log=print)
old_ids = {r["fact_id"] for r in stored if r["run_date"] == last}
new_ids = {f.fact_id for f in new}
print(f"\nstored {len(old_ids)}, new {len(new_ids)}, in both {len(old_ids & new_ids)}")
print("left out now:")
for r in sorted((r for r in stored if r["run_date"] == last and r["fact_id"] not in new_ids), key=lambda r: r["rank"]):
    print(f"  #{r['rank']} [{r['entity']}] {r['text'][:110]!r}")
print("new in:")
for f in new:
    if f.fact_id not in old_ids:
        print(f"  [{f.entity}] {f.final[:110]!r}")

week = Counter(s for r in stored if r["run_date"] > (date.fromisoformat(last) - timedelta(days=7)).isoformat()
               for s in history.subjects(r["entity"]))
print("\nstored drafts of the last 7 days, most named subjects:", week.most_common(12))

print("\n=== editor: tonight's short list, old vs new ===")
cdays = sorted({r["run_date"] for r in wh.read("tweets.candidates", ["run_date"], {"run_date": (">=", (today - timedelta(days=3)).isoformat())})})
cday = cdays[-1]
cands = wh.read("tweets.candidates", None, {"run_date": cday})
tonight = date.fromisoformat(cday) + timedelta(days=1)
past = wh.read("tweets.editor", ["candidate_id", "run_date"], {"run_date": (">=", (tonight - timedelta(days=14)).isoformat())})
old_told = {p["candidate_id"] for p in past if p["run_date"] < tonight.isoformat()}
old_short = [c for c in editor.choose([c for c in cands if c["candidate_id"] not in old_told])]
told = history.load(wh, tonight, drafts_before=cday, editor_before=tonight.isoformat())
new_short = editor.choose(cands, told)
print(f"candidates of {cday}: {len(cands)}; short list old {len(old_short)}, new {len(new_short)}")
gone = [c for c in old_short if c["candidate_id"] not in {n["candidate_id"] for n in new_short}]
print(f"left out of the short list now ({len(gone)}):")
for c in gone:
    why = told.blocks(c["candidate_id"]) or ("subject full" if told.full(c.get("subject")) else "pushed out by the caps")
    print(f"  {why:<12} [{c['subject']}] {c['headline'][:100]!r}")
print(wh.usage())
