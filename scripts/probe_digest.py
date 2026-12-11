"""Read-only: render this week's digest from the real warehouse (no ensure, no usage row)."""
from datetime import date
from football import digest
from football.warehouse import BigQueryWarehouse

wh = BigQueryWarehouse()
real_read = wh.read
wh.read = lambda t, c=None, w=None: [] if t == "core.usage" else real_read(t, c, w)
digest.write(wh, date.today())
print(wh.usage())
