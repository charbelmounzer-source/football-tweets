"""TEMPORARY probe (read-only): build the phone page from the real tables, print it to the log."""
import base64, io, os, sys, tarfile
from datetime import date
sys.path.insert(0, os.getcwd())
from football import page
from football.warehouse import BigQueryWarehouse

wh = BigQueryWarehouse(os.environ.get("BQ_PROJECT"))      # no ensure(), no usage row: reads only
page.build(wh, date.today(), "site")
print(wh.usage())
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w:gz") as t:
    t.add("site", arcname="site")
print("SITE-BEGIN"); print(base64.b64encode(buf.getvalue()).decode()); print("SITE-END")
