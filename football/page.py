"""The phone page: the last days' tweets, ready to copy into X.

  python -m football page --out site       # site/index.html + site/charts/*.png

Both workflows run it after their own step and publish `site/` with GitHub Pages, so the page
always shows both sources, whichever ran last. It only reads (tweets.editor and tweets.drafts,
a few hundred rows: a few MB of BigQuery) and redraws the editor's charts from their stored specs.

One section per day, newest first: the AI editor's tweets (with their chart) then the daily
drafts. Each tweet has a Copy button; a tweet with a chart also has Share, which hands the
picture and the text to the phone's share sheet (pick X there: the post opens with the chart).
"""

import html
import os
from datetime import datetime, timedelta, timezone

from . import charts

DAYS = 7
LIMIT = 280                                     # X's limit for a normal account
TITLE = "Football tweets"


def collect(wh, today, days=DAYS):
    """-> list of (day, editor rows, draft rows), newest day first, only days with something."""
    since = (today - timedelta(days=days - 1)).isoformat()
    ed = wh.read("tweets.editor", ["run_date", "rank", "kind", "text", "chart", "candidate_id", "created_at"],
                 {"run_date": (">=", since)})
    dr = wh.read("tweets.drafts", ["run_date", "rank", "type", "league", "text", "created_at"],
                 {"run_date": (">=", since)})
    out = []
    for day in sorted({r["run_date"] for r in ed + dr}, reverse=True):
        out.append((day, sorted([r for r in ed if r["run_date"] == day], key=lambda r: r["rank"]),
                    sorted([r for r in dr if r["run_date"] == day], key=lambda r: r["rank"])))
    return out


def _when(created_at):
    """'2026-12-12 01:23:45' -> '01:23 UTC' (empty when unknown)."""
    return f"{str(created_at)[11:16]} UTC" if created_at else ""


def _day_title(day, today):
    d = datetime.fromisoformat(day).date()
    name = d.strftime("%a %d %b").replace(" 0", " ")
    if d == today:
        return f"Today · {name}"
    if d == today - timedelta(days=1):
        return f"Yesterday · {name}"
    return name


def _tweet(text, meta, chart=None):
    n = len(text)
    count = f'<span class="count{" over" if n > LIMIT else ""}">{n}/{LIMIT}</span>'
    img = f'<img src="{chart}" alt="chart" loading="lazy">' if chart else ""
    share = f'<button class="share" data-img="{chart}">Share with chart</button>' if chart else ""
    return (f'<article>{img}<p class="text">{html.escape(text)}</p>'
            f'<div class="row"><span class="meta">{html.escape(meta)} · {count}</span>'
            f'<span class="buttons"><button class="copy">Copy</button>{share}</span></div></article>')


def render(days, today, built_at, chart_paths):
    """The page as one HTML string. chart_paths: {(day, rank): relative png path} of drawn charts."""
    parts = []
    for i, (day, ed, dr) in enumerate(days):
        body = []
        if ed:
            body.append(f'<h3>AI editor · {len(ed)}<span class="when">{_when(ed[0]["created_at"])}</span></h3>')
            body += [_tweet(r["text"], r["kind"] or "", chart_paths.get((day, r["rank"]))) for r in ed]
        if dr:
            body.append(f'<h3>Daily drafts · {len(dr)}<span class="when">{_when(dr[0]["created_at"])}</span></h3>')
            body += [_tweet(r["text"], " · ".join(x for x in (r["type"], r["league"]) if x)) for r in dr]
        opened = " open" if i == 0 else ""
        parts.append(f'<details{opened}><summary>{_day_title(day, today)}'
                     f'<span class="when">{len(ed)} AI · {len(dr)} drafts</span></summary>{"".join(body)}</details>')
    content = "".join(parts) or '<p class="empty">No tweets in the last days.</p>'
    return PAGE.format(title=TITLE, updated=built_at.strftime("%d %b %H:%M UTC").lstrip("0"),
                       content=content, script=SCRIPT, style=STYLE)


def build(wh, today, out_dir, days=DAYS, log=print):
    """Write out_dir/index.html and the editor's charts. -> path of index.html."""
    found = collect(wh, today, days)
    chart_dir = os.path.join(out_dir, "charts")
    os.makedirs(chart_dir, exist_ok=True)
    paths = {}
    for day, ed, _ in found:
        for r in ed:
            if r["chart"]:
                name = f"{day}-{r['rank']}-{charts.slug(r['candidate_id'] or '')}.png"
                try:
                    if charts.render(r["chart"], os.path.join(chart_dir, name)):
                        paths[(day, r["rank"])] = f"charts/{name}"
                except Exception as e:                       # noqa: BLE001 - one bad spec loses one picture
                    log(f"page: chart of {day} #{r['rank']} not drawn: {e}")
    with open(os.path.join(out_dir, "icon.png"), "wb") as f:
        f.write(_icon())
    built = datetime.now(timezone.utc)
    index = os.path.join(out_dir, "index.html")
    with open(index, "w", encoding="utf-8") as f:
        f.write(render(found, today, built, paths))
    n_ed = sum(len(e) for _, e, _ in found)
    n_dr = sum(len(d) for _, _, d in found)
    log(f"page: {len(found)} day(s), {n_ed} editor tweets ({len(paths)} charts), {n_dr} drafts -> {index}")
    return index


def _icon():
    """The home-screen icon: 180 x 180 PNG, house colours."""
    import io
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(1.8, 1.8), dpi=100)
    fig.patch.set_facecolor(charts.SURFACE)
    fig.text(0.5, 0.5, "FT", ha="center", va="center", fontsize=58, fontweight="bold", color=charts.ACCENT)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=100, facecolor=charts.SURFACE)
    plt.close(fig)
    return buf.getvalue()


STYLE = """
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:#111;color:#efefef;font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
  padding:0 12px 40px;max-width:640px;margin:auto}
header{position:sticky;top:0;background:#111;padding:14px 2px 10px;z-index:2;border-bottom:1px solid #2a2a2a}
h1{font-size:20px;margin:0}
.updated{color:#9c9c9c;font-size:13px}
details{margin-top:14px}
summary{font-weight:700;font-size:18px;padding:8px 2px;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
summary::before{content:"▸ ";color:#9c9c9c}
details[open] summary::before{content:"▾ "}
h3{font-size:14px;text-transform:uppercase;letter-spacing:.04em;color:#338ced;margin:16px 2px 8px}
.when{color:#9c9c9c;font-weight:400;font-size:13px;margin-left:8px;text-transform:none;letter-spacing:0}
article{background:#1c1c1c;border:1px solid #2a2a2a;border-radius:12px;padding:12px;margin-bottom:10px}
article img{width:100%;border-radius:8px;display:block;margin-bottom:10px}
.text{margin:0 0 10px;white-space:pre-wrap;word-wrap:break-word}
.row{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.meta{color:#9c9c9c;font-size:12px}
.count.over{color:#eb6263;font-weight:700}
.buttons{display:flex;gap:8px}
button{font:inherit;font-size:15px;font-weight:600;border:0;border-radius:999px;padding:8px 16px;
  background:#338ced;color:#fff;cursor:pointer}
button.share{background:#2a2a2a;color:#efefef;border:1px solid #444}
button.done{background:#00a888}
.empty{color:#9c9c9c;margin-top:24px}
"""

SCRIPT = """
const files={};                                  // charts fetched ahead: share must run inside the tap
document.querySelectorAll('button.share').forEach(b=>{
  fetch(b.dataset.img).then(r=>r.blob()).then(x=>{files[b.dataset.img]=new File([x],'chart.png',{type:'image/png'})}).catch(()=>{})});
function textOf(b){return b.closest('article').querySelector('.text').textContent}
function flash(b,label){const old=b.textContent;b.textContent=label;b.classList.add('done');
  setTimeout(()=>{b.textContent=old;b.classList.remove('done')},1500)}
function copy(t){
  if(navigator.clipboard&&window.isSecureContext)return navigator.clipboard.writeText(t);
  const a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();
  document.execCommand('copy');a.remove();return Promise.resolve()}
document.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;
  const text=textOf(b);
  if(b.classList.contains('copy')){copy(text).then(()=>flash(b,'Copied'),()=>flash(b,'Failed'));return}
  if(b.classList.contains('share')){
    const file=files[b.dataset.img];
    copy(text).catch(()=>{});                    // the text is on the clipboard too, in case X drops it
    if(file&&navigator.canShare&&navigator.canShare({files:[file]})){
      navigator.share({files:[file],text}).catch(err=>{if(err.name!=='AbortError')flash(b,'Failed')});
    }else{window.open(b.dataset.img,'_blank');flash(b,'Text copied')}
  }
});
"""

PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Tweets">
<meta name="theme-color" content="#111111">
<link rel="apple-touch-icon" href="icon.png"><link rel="icon" href="icon.png">
<title>{title}</title><style>{style}</style></head>
<body><header><h1>{title}</h1><div class="updated">Updated {updated} · nothing here is posted automatically</div></header>
<main>{content}</main><script>{script}</script></body></html>
"""
