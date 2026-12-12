"""The AI editor: Claude Code (the owner's subscription) picks and writes a few tweets a night.

  1. Read the latest day's candidates (tweets.candidates) and what was told before (history.py:
     the editor's earlier nights and the drafts of the days before the candidates' day).
  2. Give Claude a short list (best first, a few per kind, no repeat: same fact 14 days, same
     story 10 days, a team or player already in 2 tweets in 7 days), the editor's tweets of the
     last 14 days and the style rules of config/editor_prompt.md; it answers with JSON:
     candidate id, text, chart yes/no.
  3. Python checks every tweet: known candidate, length, and every number in the text must
     appear in the candidate's own line or data; at most 2 tweets of the night (with the last
     7 days) about one team or player. A tweet that fails is dropped, never fixed.
  4. Kept tweets go to tweets.editor; their charts are drawn; the tokens used go to core.usage.

Claude runs once, one turn, no tools, from an empty folder. If it fails, nothing is stored:
the normal drafts of the daily run are not touched.
"""

import json
import os
import re
import subprocess
import tempfile
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import charts, history

PROMPT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "config", "editor_prompt.md")
PICKS = 5
MAX_CANDIDATES = 40               # what Claude reads: keeps a run small (the owner is on Pro)
MAX_PER_KIND = 6                  # so scout kinds are not crowded out by one pattern
MAX_LENGTH = 280
MODEL = "sonnet"
TIMEOUT = 600                     # seconds
TOKEN_WARN = 60_000               # flagged in the summary above this, while we calibrate
DT = "%Y-%m-%d %H:%M:%S"
ALWAYS_OK = {"5", "90"}           # "top 5 leagues", "per 90"

NUMBER = re.compile(r"(?<![\w])[-+]?\d+(?:[.,]\d+)?")


def numbers(text):
    """Every number in a text, normalised: '21.0' -> '21', '+5.5' -> '5.5', '1,5' -> '1.5'."""
    out = set()
    for m in NUMBER.findall(text or ""):
        v = m.lstrip("+-").replace(",", ".")
        try:
            f = float(v)
        except ValueError:
            continue
        out.add(f"{f:g}")
    return out


def check(tweet, cand):
    """-> None if the tweet may be kept, else the reason it is dropped."""
    if cand is None:
        return "unknown candidate id"
    text = (tweet.get("text") or "").strip()
    if not text:
        return "empty text"
    if len(text) > MAX_LENGTH:
        return f"{len(text)} characters"
    allowed = numbers(cand["headline"]) | numbers(cand.get("data")) | numbers(cand.get("chart")) | ALWAYS_OK
    unknown = sorted(numbers(text) - allowed)
    if unknown:
        return "numbers not in the evidence: " + ", ".join(unknown)
    return None


def choose(cands, told=None):
    """Half pattern facts, half scout facts (their scores are not on one scale), best first
    within each, at most MAX_PER_KIND per kind, nothing `told` (a history.Told) blocks."""
    told = told or history.Told([], "2000-01-01")
    out = []
    for source in ("pattern", "scout"):
        per_kind, taken = Counter(), 0
        for c in sorted((c for c in cands if c.get("source", "pattern") == source), key=lambda c: c["rank"]):
            if per_kind[c["kind"]] >= MAX_PER_KIND or told.blocks(c["candidate_id"]) or told.full(c.get("subject")):
                continue
            per_kind[c["kind"]] += 1
            out.append(c)
            taken += 1
            if taken >= MAX_CANDIDATES // 2:
                break
    return sorted(out, key=lambda c: c["rank"])


def prompt(short, recent):
    lines = [f"{c['candidate_id']} | {c['kind']} | {c['headline']}" + (" [chart]" if c.get("chart") else "")
             for c in short]
    with open(PROMPT_FILE, encoding="utf-8") as f:
        template = f.read()
    return template.format(picks=PICKS, candidates="\n".join(lines),
                           recent="\n".join(f"- {t}" for t in recent) or "- none yet")


def ask_claude(text, run=subprocess.run):
    """One headless Claude Code call. -> (answer text, tokens used, raw result dict)."""
    with tempfile.TemporaryDirectory() as empty:
        p = run(["claude", "-p", "--output-format", "json", "--model", MODEL, "--max-turns", "1"],
                input=text, capture_output=True, text=True, timeout=TIMEOUT, cwd=empty)
    if p.returncode != 0 and not p.stdout.strip():
        raise RuntimeError(f"claude exited with {p.returncode}: {p.stderr.strip()[-500:]}")
    res = json.loads(p.stdout)
    u = res.get("usage") or {}
    tokens = sum(u.get(k) or 0 for k in ("input_tokens", "output_tokens",
                                         "cache_creation_input_tokens", "cache_read_input_tokens"))
    if res.get("is_error") or res.get("subtype") not in (None, "success"):
        raise RuntimeError(f"claude: {res.get('subtype')} {str(res.get('result'))[:300]}")
    return res.get("result") or "", tokens, res


def parse(answer):
    """The JSON list in Claude's answer (tolerates a ```json fence around it)."""
    m = re.search(r"\[.*\]", answer, re.S)
    if not m:
        raise ValueError("no JSON list in the answer")
    items = json.loads(m.group(0))
    return [t for t in items if isinstance(t, dict)]


def run(wh, today, md_path=None, charts_dir=None, dry_run=False, ask=ask_claude, log=print):
    """-> list of kept tweets. Sets wh.tokens for core.usage."""
    last = sorted({r["run_date"] for r in wh.read("tweets.candidates", ["run_date"],
                                                   {"run_date": (">=", (today - timedelta(days=3)).isoformat())})})
    if not last:
        log("Editor: no candidates in the last 3 days, nothing to do.")
        return []
    day = last[-1]
    cands = wh.read("tweets.candidates", None, {"run_date": day})
    told = history.load(wh, today, drafts_before=day, editor_before=today.isoformat())
    since = (today - timedelta(days=history.REPEAT_DAYS)).isoformat()
    past = [p for p in wh.read("tweets.editor", ["text", "run_date", "rank"], {"run_date": (">=", since)})
            if p["run_date"] < today.isoformat()]
    short = choose(cands, told)
    text = prompt(short, [p["text"] for p in sorted(past, key=lambda p: (p["run_date"], p["rank"]))])
    log(f"Editor: {len(short)} of {len(cands)} candidates of {day} sent to Claude ({len(text):,} characters)")

    answer, tokens, raw = ask(text)
    wh.tokens = tokens
    by_id = {c["candidate_id"]: c for c in short}
    kept, dropped, tonight = [], [], Counter()
    for t in parse(answer):
        cand = by_id.get(t.get("id"))
        why = check(t, cand)
        if not why and any(k["candidate_id"] == cand["candidate_id"] for k in kept):
            why = "same candidate twice"
        if not why and told.full(cand.get("subject"), tonight):
            why = f"{cand.get('subject')} already in {history.MAX_PER_SUBJECT} tweets in {history.SUBJECT_DAYS} days"
        if why:
            dropped.append((t, why))
            continue
        tonight.update(history.subjects(cand.get("subject")))
        use_chart = bool(t.get("chart")) and bool(cand.get("chart"))
        kept.append({"candidate_id": cand["candidate_id"], "kind": cand["kind"], "text": t["text"].strip(),
                     "subject": cand.get("subject"),
                     "chart": cand["chart"] if use_chart else None, "headline": cand["headline"],
                     "score": cand["score"]})
    log(f"Editor: {len(kept)} tweets kept, {len(dropped)} dropped, {tokens:,} tokens"
        + (f" (over the {TOKEN_WARN:,} guide)" if tokens > TOKEN_WARN else ""))
    for t, why in dropped:
        log(f"  dropped ({why}): {str(t.get('text'))[:120]}")

    paths = {}
    if charts_dir:
        os.makedirs(charts_dir, exist_ok=True)
        for i, k in enumerate(kept, 1):
            if k["chart"]:
                paths[i] = charts.render(k["chart"], os.path.join(charts_dir, f"editor-{i}-{charts.slug(k['candidate_id'])}.png"))

    stamp = today.isoformat()
    if not dry_run:
        created = datetime.now(timezone.utc).strftime(DT)
        wh.replace("tweets.editor", [{
            "run_date": stamp, "rank": i, "candidate_date": day, "candidate_id": k["candidate_id"],
            "kind": k["kind"], "text": k["text"], "length": len(k["text"]), "chart": k["chart"],
            "evidence": k["headline"], "tokens": tokens if i == 1 else None, "status": "draft",
            "created_at": created, "posted_at": None, "tweet_id": None, "subject": k["subject"]}
            for i, k in enumerate(kept, 1)], {"run_date": stamp})

    if md_path:
        with open(md_path, "w", encoding="utf-8") as out:
            out.write(f"# Editor - {stamp}\n\nClaude ({MODEL}) picked from {len(short)} candidates of {day}: "
                      f"{len(kept)} kept, {len(dropped)} dropped by the number check. "
                      f"{tokens:,} tokens.\n")
            for i, k in enumerate(kept, 1):
                chart = f" · chart: `{os.path.basename(paths[i])}`" if paths.get(i) else " · text only"
                out.write(f"\n---\n\n### {i}. {k['kind']}{chart}\n\n{k['text']}\n\n"
                          f"<sub>Evidence: {k['headline']}</sub>\n")
            for t, why in dropped:
                out.write(f"\n---\n\n**Dropped** ({why}): {t.get('text')}\n")
    return kept
