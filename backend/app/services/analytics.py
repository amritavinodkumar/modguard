"""Dashboard and community-health aggregations."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

from .analyzer import HARMFUL

HARM = HARMFUL | {"threat"}


def health_score(comments: list) -> int:
    """0-100. Starts at 75, rewarded by positive share, penalised by harmful and spam share.
    Documented, simple formula so creators can reason about it."""
    a = [c for c in comments if c.analyzed]
    if not a:
        return 0
    n = len(a)
    pos = sum(c.sentiment == "positive" for c in a) / n
    neg = sum(c.sentiment == "negative" for c in a) / n
    harm = sum(c.category in HARM for c in a) / n
    severe = sum(c.severity in {"high", "critical"} for c in a) / n
    spam = sum(c.category == "spam" for c in a) / n
    score = 75 + 30 * pos - 10 * neg - 90 * harm - 60 * severe - 35 * spam
    return int(max(0, min(100, round(score))))


def _day(c):
    return (c.published_at or c.created_at).date().isoformat()


def overview(comments: list, posts: list, actions: list) -> dict:
    a = [c for c in comments if c.analyzed]
    cats = Counter(c.category for c in a)
    sent = Counter(c.sentiment for c in a)
    pending_review = sum(1 for c in a if c.flagged and c.status == "pending")
    by_post = defaultdict(list)
    for c in comments:
        by_post[c.post_id].append(c)
    post_rows = []
    for p in sorted(posts, key=lambda x: x.created_at, reverse=True)[:8]:
        cs = by_post.get(p.id, [])
        an = [c for c in cs if c.analyzed]
        post_rows.append({"id": p.id, "title": p.title, "platform": p.platform, "source": p.source, "url": p.url,
                          "comments": len(cs), "analyzed": len(an),
                          "harmful": sum(c.category in HARM for c in an),
                          "spam": sum(c.category == "spam" for c in an),
                          "health": health_score(an) if an else None})
    platforms = []
    for plat in sorted({c.platform for c in comments}):
        pc = [c for c in a if c.platform == plat]
        platforms.append({"platform": plat, "total": len(pc), "harmful": sum(c.category in HARM for c in pc),
                          "spam": sum(c.category == "spam" for c in pc), "health": health_score(pc)})
    return {
        "totals": {
            "comments": len(comments), "analyzed": len(a),
            "harassment": sum(cats[k] for k in ("harassment", "hate_speech", "threat")),
            "spam": cats["spam"], "needs_review": pending_review,
            "flagged": sum(c.flagged for c in a), "posts": len(posts),
        },
        "health_score": health_score(a),
        "sentiment": [{"name": k, "value": sent.get(k, 0)} for k in ("positive", "neutral", "negative")],
        "categories": [{"name": k, "value": v} for k, v in cats.most_common()],
        "recent_posts": post_rows,
        "platforms": platforms,
        "recent_actions": [{"id": x.id, "action": x.action, "execution": x.execution, "comment_text": x.comment_text[:140],
                            "author": x.author_name, "category": x.category, "platform": x.platform,
                            "created_at": x.created_at.isoformat()} for x in actions[:8]],
    }


def health(comments: list, posts: list, actions: list) -> dict:
    a = [c for c in comments if c.analyzed]
    days: dict[str, Counter] = defaultdict(Counter)
    for c in a:
        d = days[_day(c)]
        d["total"] += 1
        d[c.sentiment] += 1
        if c.category in HARM:
            d["harmful"] += 1
        if c.category == "spam":
            d["spam"] += 1
    trend = []
    for k in sorted(days)[-30:]:
        d = days[k]
        trend.append({"date": k, "total": d["total"], "positive": d["positive"], "neutral": d["neutral"],
                      "negative": d["negative"], "harmful": d["harmful"], "spam": d["spam"]})
    by_post = defaultdict(list)
    for c in a:
        by_post[c.post_id].append(c)
    post_cmp = []
    for p in posts:
        cs = by_post.get(p.id, [])
        if not cs:
            continue
        n = len(cs)
        post_cmp.append({"id": p.id, "title": (p.title or f"Post {p.id}")[:40], "platform": p.platform, "total": n,
                         "positive": sum(c.sentiment == "positive" for c in cs),
                         "negative": sum(c.sentiment == "negative" for c in cs),
                         "harmful": sum(c.category in HARM for c in cs),
                         "spam": sum(c.category == "spam" for c in cs), "health": health_score(cs)})
    post_cmp.sort(key=lambda x: -x["total"])
    plat = []
    for name in sorted({c.platform for c in a}):
        cs = [c for c in a if c.platform == name]
        n = len(cs)
        plat.append({"platform": name, "total": n,
                     "positive_pct": round(100 * sum(c.sentiment == "positive" for c in cs) / n, 1),
                     "negative_pct": round(100 * sum(c.sentiment == "negative" for c in cs) / n, 1),
                     "harmful_pct": round(100 * sum(c.category in HARM for c in cs) / n, 1),
                     "spam_pct": round(100 * sum(c.category == "spam" for c in cs) / n, 1),
                     "health": health_score(cs)})
    act_days: dict[str, Counter] = defaultdict(Counter)
    for x in actions:
        act_days[x.created_at.date().isoformat()][x.action] += 1
    mod_hist = [{"date": k, **dict(v)} for k, v in sorted(act_days.items())[-30:]]
    sev = Counter(c.severity for c in a if c.category in HARM | {"spam"})
    return {
        "health_score": health_score(a),
        "sentiment": [{"name": k, "value": sum(c.sentiment == k for c in a)} for k in ("positive", "neutral", "negative")],
        "trend": trend, "posts": post_cmp[:12], "platforms": plat, "moderation_history": mod_hist,
        "severity": [{"name": k, "value": sev.get(k, 0)} for k in ("low", "medium", "high", "critical")],
        "action_totals": dict(Counter(x.action for x in actions)),
        "criticism_vs_harassment": {
            "criticism": sum(c.category == "criticism" for c in a),
            "negative_opinion": sum(c.category == "negative_opinion" for c in a),
            "harassment": sum(c.category in {"harassment", "hate_speech", "threat"} for c in a),
        },
    }
