"""
Repeated-harassment pattern analysis.

Evidence-first: every pattern carries the comments that support it and a plain-language confidence level.
We deliberately avoid calling any account "malicious" or "coordinated". The strongest label is
"possible coordinated activity — needs review", and only when several distinct accounts post near-duplicate
harmful text within a short window.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import timedelta

from .analyzer import HARMFUL

HARM = HARMFUL | {"threat"}


def _shingles(text: str) -> set[str]:
    words = re.findall(r"[\w஀-௿]+", text.lower())
    if len(words) < 3:
        return set(words)
    return {" ".join(words[i:i + 2]) for i in range(len(words) - 1)}


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _ev(c) -> dict:
    return {"comment_id": c.id, "text": c.text, "author": c.author_name or c.author_id, "post_id": c.post_id,
            "post_title": c.post.title if c.post else "", "category": c.category, "severity": c.severity,
            "published_at": (c.published_at or c.created_at).isoformat()}


def analyze_patterns(comments: list) -> dict:
    analyzed = [c for c in comments if c.analyzed]
    harmful = [c for c in analyzed if c.category in HARM]

    # 1. Repeat authors of harmful comments
    by_author: dict[str, list] = defaultdict(list)
    for c in harmful:
        by_author[c.author_id].append(c)
    repeat_authors = []
    for author, items in by_author.items():
        if len(items) < 2 or author in {"", "unknown"}:
            continue
        posts = {c.post_id for c in items}
        level = "strong" if len(items) >= 4 or len(posts) >= 3 else "moderate" if len(items) >= 3 or len(posts) >= 2 else "limited"
        repeat_authors.append({
            "author_id": author, "author_name": items[0].author_name or author,
            "harmful_count": len(items), "posts_affected": len(posts),
            "categories": sorted({c.category for c in items}),
            "evidence_level": level,
            "summary": f"{len(items)} harmful comments across {len(posts)} post(s). "
                       + ("Pattern of repeated targeting — review recommended." if level != "limited"
                          else "Small sample; keep monitoring before drawing conclusions."),
            "evidence": [_ev(c) for c in sorted(items, key=lambda x: x.published_at or x.created_at)][:10],
        })
    repeat_authors.sort(key=lambda x: (-x["harmful_count"], -x["posts_affected"]))

    # 2. Similar abusive comments (near-duplicate clusters)
    sh = {c.id: _shingles(c.text) for c in harmful}
    clusters: list[list] = []
    used: set[int] = set()
    for i, c in enumerate(harmful):
        if c.id in used:
            continue
        group = [c]
        for d in harmful[i + 1:]:
            if d.id not in used and _jaccard(sh[c.id], sh[d.id]) >= 0.5:
                group.append(d)
        if len(group) >= 2:
            used.update(x.id for x in group)
            clusters.append(group)
    similar = []
    coordinated = []
    for g in clusters:
        authors = {x.author_id for x in g}
        posts = {x.post_id for x in g}
        times = sorted((x.published_at or x.created_at) for x in g)
        span = times[-1] - times[0]
        item = {
            "size": len(g), "distinct_authors": len(authors), "posts_affected": len(posts),
            "time_span_minutes": int(span.total_seconds() // 60),
            "example": g[0].text, "evidence": [_ev(x) for x in g][:10],
        }
        similar.append(item)
        # densest 2-hour window: how many distinct accounts posted this text close together?
        best = set()
        ordered = sorted(g, key=lambda x: x.published_at or x.created_at)
        for k, start in enumerate(ordered):
            t0 = start.published_at or start.created_at
            win = {x.author_id for x in ordered[k:] if (x.published_at or x.created_at) - t0 <= timedelta(hours=2)}
            best = win if len(win) > len(best) else best
        if len(best) >= 3:
            item["window_authors"] = len(best)
            coordinated.append({**item,
                                "assessment": "Possible coordinated activity — needs human review",
                                "reasoning": f"{len(best)} different accounts posted near-identical harmful text within a "
                                             "2-hour window. This can also be coincidence or a "
                                             "shared meme; it is not proof of coordination."})
    similar.sort(key=lambda x: -x["size"])

    # 3. Suspicious behaviour: bursts / duplicate text from one account (any category)
    by_author_all: dict[str, list] = defaultdict(list)
    for c in analyzed:
        by_author_all[c.author_id].append(c)
    suspicious = []
    for author, items in by_author_all.items():
        if author in {"", "unknown"} or len(items) < 3:
            continue
        items.sort(key=lambda x: x.published_at or x.created_at)
        reasons = []
        texts = [re.sub(r"\W+", " ", x.text.lower()).strip() for x in items]
        dupes = len(texts) - len(set(texts))
        if dupes >= 2:
            reasons.append(f"posted the same text {dupes + 1} times")
        for j in range(len(items) - 3):
            a, b = items[j].published_at or items[j].created_at, items[j + 3].published_at or items[j + 3].created_at
            if b - a <= timedelta(minutes=10):
                reasons.append("4+ comments within 10 minutes")
                break
        spam_n = sum(1 for x in items if x.category == "spam")
        if spam_n >= 3:
            reasons.append(f"{spam_n} comments classified as spam")
        if reasons:
            suspicious.append({"author_id": author, "author_name": items[0].author_name or author,
                               "comment_count": len(items), "reasons": reasons,
                               "evidence": [_ev(x) for x in items][:8]})
    suspicious.sort(key=lambda x: -x["comment_count"])

    # 4. Most targeted posts
    per_post: dict[int, dict] = {}
    for c in analyzed:
        p = per_post.setdefault(c.post_id, {"post_id": c.post_id, "title": c.post.title if c.post else "",
                                            "platform": c.platform, "total": 0, "harmful": 0, "authors": set()})
        p["total"] += 1
        if c.category in HARM:
            p["harmful"] += 1
            p["authors"].add(c.author_id)
    targeted = []
    for p in per_post.values():
        if p["harmful"]:
            targeted.append({**{k: v for k, v in p.items() if k != "authors"},
                             "distinct_harmful_authors": len(p["authors"]),
                             "harmful_rate": round(p["harmful"] / p["total"], 3)})
    targeted.sort(key=lambda x: (-x["harmful"], -x["harmful_rate"]))

    return {
        "summary": {
            "harmful_comments": len(harmful),
            "repeat_authors": len(repeat_authors),
            "similar_clusters": len(similar),
            "possible_coordination": len(coordinated),
            "suspicious_accounts": len(suspicious),
        },
        "repeat_authors": repeat_authors[:25],
        "similar_clusters": similar[:20],
        "possible_coordination": coordinated[:10],
        "suspicious_behaviour": suspicious[:20],
        "targeted_posts": targeted[:15],
        "disclaimer": "Patterns are statistical signals for creator review, not determinations about any person's intent.",
    }
