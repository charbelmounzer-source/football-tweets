"""Charts for tweets: one house style, drawn from the scout's chart specs (tweets.candidates.chart).

Three types today, each a PNG of 1600 x 900 (16:9, what X shows uncropped):
  bars      ranked list, one bar per row, value at the end        {"rows": [{label, team, value}]}
  dumbbell  two values per row, e.g. xG -> goals                  {"rows": [{label, team, a, b, a_label, b_label}]}
  venn      2-3 thresholds, the few players inside all of them   {"sets": [{label, members}], "highlight": [...]}

Rules of the house style: dark surface, one accent hue, no player photos or drawn faces,
every number written on the chart is the number in the spec (nothing computed here but layout).
"""

import json
import os
import re

import matplotlib

matplotlib.use("Agg")                       # no screen: draw to files
import matplotlib.pyplot as plt             # noqa: E402
from matplotlib.patches import Circle       # noqa: E402
from matplotlib.ticker import MaxNLocator   # noqa: E402

SURFACE = "#191919"
TEXT = "#efefef"
MUTED = "#9c9c9c"
GRID = "#383838"
ACCENT = "#338ced"                          # blue: the main series
ACCENT_SOFT = "#1b64be"                     # the other rows of a ranking
OVER, UNDER = "#338ced", "#eb6263"          # diverging pair: above / below expectation
SETS = ["#338ced", "#e76624", "#00a888"]    # blue, orange, aqua (validated for dark, 3 together)
FOOTER = "Data: FotMob · Europe's top 5 leagues"

W, H, DPI = 16, 9, 100                      # 1600 x 900 px

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 15, "text.color": TEXT,
    "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": TEXT,
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
})


def _decimals(values):
    """Same number of decimals on every row of a chart: 0, 1 or 2, as the data needs."""
    need = 0
    for v in values:
        for d in (0, 1, 2):
            if abs(round(v, d) - v) < 1e-9:
                break
        need = max(need, d)
    return need


def _frame(title, subtitle):
    fig = plt.figure(figsize=(W, H), dpi=DPI)
    fig.text(0.04, 0.93, title, fontsize=30, fontweight="bold", va="top")
    if subtitle:
        fig.text(0.04, 0.855, subtitle, fontsize=18, color=MUTED, va="top")
    fig.text(0.04, 0.035, FOOTER, fontsize=12, color=MUTED)
    return fig


def _axes(fig):
    ax = fig.add_axes([0.30, 0.10, 0.62, 0.70])
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="y", length=0, labelsize=17)
    ax.tick_params(axis="x", length=0, labelsize=13)
    ax.grid(axis="x", color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    return ax


def _names(ax, y, rows):
    """Row names left of the plot: the name in white, the team under it in grey."""
    ax.set_yticks([])
    tr = ax.get_yaxis_transform()                        # x in axes units, y in data units
    for yi, r in zip(y, rows):
        team = r.get("team") if r.get("team") and r["team"] != r["label"] else None
        ax.annotate(r["label"], (-0.02, yi), xycoords=tr, xytext=(0, 9 if team else 0),
                    textcoords="offset points", ha="right", va="center", fontsize=18, color=TEXT)
        if team:
            ax.annotate(team, (-0.02, yi), xycoords=tr, xytext=(0, -12), textcoords="offset points",
                        ha="right", va="center", fontsize=13, color=MUTED)


def bars(spec):
    rows = spec["rows"]
    fig = _frame(spec["title"], spec.get("subtitle"))
    ax = _axes(fig)
    y = list(range(len(rows)))[::-1]                     # first row on top
    vals = [r["value"] for r in rows]
    colors = [ACCENT if r["value"] == vals[0] else ACCENT_SOFT for r in rows]
    ax.barh(y, vals, height=0.62, color=colors)
    top, dec = max(vals) or 1, _decimals(vals)
    for yi, v in zip(y, vals):
        ax.text(v + top * 0.012, yi, f"{v:.{dec}f}", va="center", fontsize=18, fontweight="bold")
    _names(ax, y, rows)
    ax.set_xlim(0, top * 1.12)
    ax.set_xticks([])
    ax.grid(False)
    ax.spines["bottom"].set_visible(False)
    return fig


def dumbbell(spec):
    rows = spec["rows"]
    fig = _frame(spec["title"], spec.get("subtitle"))
    ax = _axes(fig)
    y = list(range(len(rows)))[::-1]
    dec = _decimals([r["b"] for r in rows])
    for yi, r in zip(y, rows):
        color = OVER if r["b"] >= r["a"] else UNDER
        ax.plot([r["a"], r["b"]], [yi, yi], color=color, linewidth=3, solid_capstyle="round", zorder=2)
        ax.scatter([r["a"]], [yi], s=150, facecolor=SURFACE, edgecolor=MUTED, linewidth=2.5, zorder=3)
        ax.scatter([r["b"]], [yi], s=170, color=color, edgecolor=SURFACE, linewidth=2, zorder=4)
        gap = r["b"] - r["a"]
        ax.text(max(r["a"], r["b"]) + 0.4, yi, f"{r['b']:.{dec}f} ({gap:+.1f})", va="center",
                fontsize=15, color=TEXT)
    lo = min(min(r["a"], r["b"]) for r in rows)
    hi = max(max(r["a"], r["b"]) for r in rows)
    ax.set_xlim(max(0, lo - (hi - lo) * 0.08 - 1), hi + (hi - lo) * 0.18 + 2)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    _names(ax, y, rows)
    a_label, b_label = rows[0]["a_label"], rows[0]["b_label"]
    fig.text(0.92, 0.855, f"○ {a_label}    ● {b_label}", fontsize=17, color=MUTED, ha="right", va="top")
    return fig


def venn(spec):
    sets = spec["sets"][:3]
    fig = _frame(spec.get("title_main") or "Only " + (" and ".join(spec["highlight"])),
                 spec.get("title"))
    ax = fig.add_axes([0.05, 0.07, 0.90, 0.76])
    ax.set_aspect("equal")
    ax.axis("off")
    r = 1.0
    if len(sets) == 3:
        centers = [(-0.55, 0.32), (0.55, 0.32), (0.0, -0.62)]
        label_at = [(-1.75, 1.15, "right"), (1.75, 1.15, "left"), (0.0, -1.85, "center")]
    else:
        centers = [(-0.3, 0.0), (0.3, 0.0)]
        label_at = [(-1.65, 0.95, "right"), (1.65, 0.95, "left")]
    for (cx, cy), s, color, (lx, ly, ha) in zip(centers, sets, SETS, label_at):
        ax.add_patch(Circle((cx, cy), r, facecolor=color, alpha=0.16, linewidth=0))
        ax.add_patch(Circle((cx, cy), r, fill=False, edgecolor=color, linewidth=3))
        ax.text(lx, ly, s["label"], ha=ha, va="center", fontsize=22, fontweight="bold", color=TEXT)
        ax.text(lx, ly - 0.2, f"{len(s['members'])} players", ha=ha, va="center", fontsize=15, color=MUTED)
    mid_y = sum(c[1] for c in centers) / len(centers)
    names = spec["highlight"]
    for i, name in enumerate(names):
        ax.text(0, mid_y + (len(names) - 1) * 0.12 - i * 0.24, name, ha="center", va="center",
                fontsize=22 if len(names) == 1 else 17, fontweight="bold", color=TEXT)
    ax.set_xlim(-3.2, 3.2)
    ax.set_ylim(-2.1, 1.6)
    return fig


DRAW = {"bars": bars, "dumbbell": dumbbell, "venn": venn}


def render(spec, path):
    """Draw one chart spec (dict or JSON string) to a PNG file. -> path, or None if the type is unknown."""
    spec = json.loads(spec) if isinstance(spec, str) else spec
    if spec.get("type") not in DRAW:
        return None
    fig = DRAW[spec["type"]](spec)
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    return path


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def render_candidates(candidates, folder, limit=15, log=print):
    """The charts of the best `limit` candidates that have one, as 01-<id>.png ... -> paths."""
    os.makedirs(folder, exist_ok=True)
    paths = []
    for c in [c for c in candidates if c.chart][:limit]:
        path = os.path.join(folder, f"{len(paths) + 1:02d}-{slug(c.candidate_id)}.png")
        if render(c.chart, path):
            paths.append(path)
    log(f"charts: {len(paths)} drawn in {folder}")
    return paths
