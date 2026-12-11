"""Read-only: draw today's real charts and print them base64 to the log (nothing written)."""
import base64, glob
from datetime import date
from football import charts, scout, tweets
from football.warehouse import BigQueryWarehouse

wh = BigQueryWarehouse()
today = date.today()
d = tweets.Data(wh, None, today)
tweets.draft(wh, today, dry_run=True, data=d, log=lambda *_: None)
found = scout.collect(wh, d, today, dry_run=True, log=lambda *_: None)
for c in found:
    if c.chart:
        print("CAND", c.candidate_id, "|", c.headline[:160])
paths = charts.render_candidates(found, "charts", limit=12)
for p in paths:
    print(f"PNG {p} " + base64.b64encode(open(p, "rb").read()).decode())
print(wh.usage())
