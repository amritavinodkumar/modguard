"""Choose the analyzer's ML decision thresholds on DEV data only.

Offensive (combined model, trained on train only): dev = Tamil dev + OLID dev.
Spam: there is no dev split, so held-out probabilities come from group-safe
leave-one-video-out (same params as the saved spam model; duplicate groups in the
held-out video are removed from training).

Offensive rule (fixed before the sweep in threshold_sweep.py; approved 2026-12-16):
    maximise the share of dev comments auto-decided (pooled Tamil + English dev), subject to,
    separately for Tamil/Tanglish dev AND English dev:
      - OFFENSIVE precision of auto-flagged comments (p >= high)       >= 0.80
      - offensive comments with p <= low, divided by ALL genuinely
        offensive comments in that language's dev set                  <= 10%
    Ties: lower pooled wrongly-cleared share, then higher pooled precision.
    If no pair meets both limits for both languages, nothing is written.
Spam rule (unchanged; one pool of held-out predictions):
    high = smallest threshold whose precision for SPAM >= 0.95
    low  = largest threshold (< high) that auto-clears at most 5% of spam
Everything between low and high is the uncertain band (Gemini, else human review).

Writes backend/ml/thresholds.json (TRACKED in Git, with the SHA-256 of the model files the
thresholds were tuned on) and §9 of ML_RESULTS.md.
Run from the repo root:  py -X utf8 scripts/tune_thresholds.py
"""
import json
import re
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import classification_report, confusion_matrix

from ml_data import PROCESSED, ROOT
from train_eval import lovo_splits, make_pipeline

MODELS = ROOT / "backend" / "ml" / "models"          # gitignored model files
THRESHOLDS = ROOT / "backend" / "ml" / "thresholds.json"  # tracked: approved thresholds
GRID = np.round(np.arange(0.01, 1.0, 0.01), 2)
TARGETS = {
    "offensive": {"precision": 0.80, "max_missed": 0.10, "positive": "OFFENSIVE", "negative": "NOT_OFFENSIVE"},
    "spam": {"precision": 0.95, "max_missed": 0.05, "positive": "SPAM", "negative": "NOT_SPAM"},
}


LANGS = ["Overall", "Tamil/Tanglish", "English"]


def offensive_metrics(p, y, low, high) -> dict:
    flag, clear = p >= high, p <= low
    pos = int(y.sum())
    return {"n": int(len(p)), "positives": pos, "auto": float((flag | clear).mean()),
            "flagged": int(flag.sum()), "flagged_offensive": int((y & flag).sum()),
            "cleared_offensive": int((y & clear).sum()),
            "precision": float(y[flag].mean()) if flag.any() else float("nan"),
            "recall": float((y & flag).sum() / pos),  # share of ALL offensive comments auto-flagged
            "missed": float((y & clear).sum() / pos),  # share of ALL offensive comments auto-cleared
            "uncertain": float((~flag & ~clear).mean())}


def offensive_all(p, y, lang, low, high) -> dict:
    out = {"Overall": offensive_metrics(p, y, low, high)}
    for l in LANGS[1:]:
        out[l] = offensive_metrics(p[lang == l], y[lang == l], low, high)
    return out


def offensive_ok(m: dict) -> bool:
    t = TARGETS["offensive"]
    return m["precision"] >= t["precision"] and m["missed"] <= t["max_missed"]  # nan precision -> False


def select_offensive(p, y, lang, must_pass=("Tamil/Tanglish", "English"), objective="Overall"):
    """Feasible (low, high, metrics) with the highest auto-decided share on `objective`, else None."""
    best, key = None, None
    for hi in GRID:
        for lo in GRID[GRID < hi]:
            m = offensive_all(p, y, lang, lo, hi)
            if all(offensive_ok(m[l]) for l in must_pass):
                o = m[objective]
                k = (round(o["auto"], 9), -o["missed"], o["precision"])
                if key is None or k > key:
                    best, key = (float(lo), float(hi), m), k
    return best


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return float(c - h), float(c + h)


def margin_table(m: dict) -> list[str]:
    """How many dev comments away from each limit, with 95% Wilson intervals."""
    t = TARGETS["offensive"]
    rows = ["| Dev set | Precision (95% CI) | Spare correct flags before < 0.80 | "
            "Wrongly cleared (95% CI) | Spare offensive comments before > 10% |", "|---|---|---|---|---|"]
    for l in LANGS[1:]:
        x = m[l]
        # precision >= 0.80  <=>  flagged_offensive >= 0.80 * flagged
        spare_p = x["flagged_offensive"] - int(np.ceil(t["precision"] * x["flagged"] - 1e-9))
        spare_m = int(np.floor(t["max_missed"] * x["positives"] + 1e-9)) - x["cleared_offensive"]
        plo, phi = wilson(x["flagged_offensive"], x["flagged"])
        mlo, mhi = wilson(x["cleared_offensive"], x["positives"])
        rows.append(f"| {l} | {x['precision']:.3f} ({plo:.3f}–{phi:.3f}) | {spare_p} of {x['flagged']} flagged | "
                    f"{x['missed']:.1%} ({mlo:.1%}–{mhi:.1%}) | {spare_m} of {x['positives']} offensive |")
    return rows


def choose(p: np.ndarray, y: np.ndarray, precision: float, max_missed: float) -> tuple[float, float]:
    high = next((t for t in GRID if (p >= t).any() and y[p >= t].mean() >= precision), 0.99)
    low = max((t for t in GRID if t < high and y[p <= t].sum() <= max_missed * y.sum()), default=0.0)
    return float(low), float(high)


def band_report(p, y, low, high, pos, neg) -> dict:
    band = np.where(p >= high, "positive", np.where(p <= low, "negative", "uncertain"))
    auto = band != "uncertain"
    y_lab = np.where(y, pos, neg)
    pred = np.where(band == "positive", pos, neg)
    rep = classification_report(y_lab[auto], pred[auto], labels=[neg, pos], output_dict=True, zero_division=0)
    return {
        "n": int(len(p)), "auto_decided": int(auto.sum()), "uncertain": int((~auto).sum()),
        "uncertain_share": float((~auto).mean()),
        "per_class": {l: {k: rep[l][k] for k in ("precision", "recall", "f1-score", "support")} for l in (neg, pos)},
        "macro_f1": rep["macro avg"]["f1-score"],
        "confusion": confusion_matrix(y_lab[auto], pred[auto], labels=[neg, pos]).tolist(),
        "positives": {"total": int(y.sum()), "auto_flagged": int((y & (band == "positive")).sum()),
                      "uncertain": int((y & (band == "uncertain")).sum()),
                      "auto_cleared": int((y & (band == "negative")).sum())},
    }


def offensive_dev():
    model = joblib.load(MODELS / "combined_offensive.joblib")
    ta = pd.read_csv(PROCESSED / "tamil_offensive.csv", keep_default_na=False)
    en = pd.read_csv(PROCESSED / "olid_offensive.csv", keep_default_na=False)
    dev = pd.concat([ta[(ta["split"] == "dev") & (ta["label"] != "")].assign(lang="Tamil/Tanglish"),
                     en[en["split"] == "dev"].assign(lang="English")], ignore_index=True)
    idx = list(model.classes_).index("OFFENSIVE")
    p = model.predict_proba(dev["text_norm"])[:, idx]
    return p, (dev["label"] == "OFFENSIVE").to_numpy(), dev["lang"].to_numpy()


def spam_oof():
    df = pd.read_csv(PROCESSED / "youtube_spam.csv", keep_default_na=False)
    params = json.loads((MODELS / "spam.json").read_text(encoding="utf-8"))["params"]
    params["ngram_range"] = tuple(params["ngram_range"])
    p = pd.Series(np.nan, index=df.index)
    for _, tr, te in lovo_splits(df, sorted(df["video"].unique())):
        m = make_pipeline(params).fit(tr["text_norm"], tr["label"])
        p[te.index] = m.predict_proba(te["text_norm"])[:, list(m.classes_).index("SPAM")]
    return p.to_numpy(), (df["label"] == "SPAM").to_numpy()


def md_block(name, r, low, high, pos, neg):
    c, m = r["per_class"], r["confusion"]
    P = r["positives"]
    return "\n".join([
        f"**{name}**: n={r['n']}; auto-decided {r['auto_decided']} ({1 - r['uncertain_share']:.1%}), "
        f"uncertain {r['uncertain']} ({r['uncertain_share']:.1%}).",
        "",
        f"On auto-decided comments (p ≤ {low} → {neg}, p ≥ {high} → {pos}): macro-F1 {r['macro_f1']:.3f}",
        "",
        "| Class | Precision | Recall | F1 | Support |", "|---|---|---|---|---|",
        *[f"| {l} | {c[l]['precision']:.3f} | {c[l]['recall']:.3f} | {c[l]['f1-score']:.3f} | {int(c[l]['support'])} |"
          for l in (neg, pos)],
        "",
        f"| true \\ predicted | {neg} | {pos} |", "|---|---|---|",
        f"| **{neg}** | {m[0][0]} | {m[0][1]} |", f"| **{pos}** | {m[1][0]} | {m[1][1]} |",
        "",
        f"Where the {P['total']} true {pos} comments go: auto-flagged {P['auto_flagged']} "
        f"({P['auto_flagged'] / P['total']:.1%}), uncertain {P['uncertain']} ({P['uncertain'] / P['total']:.1%}), "
        f"auto-cleared {P['auto_cleared']} ({P['auto_cleared'] / P['total']:.1%}).",
        "",
    ])


def main():
    out, sections = {"created": time.strftime("%Y-%m-%d"), "method": "Offensive rule" + __doc__.split("Offensive rule", 1)[1].split("Writes backend", 1)[0].rstrip()}, []

    p, y, lang = offensive_dev()
    t = TARGETS["offensive"]
    chosen = select_offensive(p, y, lang)
    if chosen is None:
        raise SystemExit("No offensive threshold pair meets both limits for Tamil and English; "
                         "backend/ml/thresholds.json left unchanged.")
    low, high, om = chosen
    next_low_missed = offensive_all(p, y, lang, round(low + 0.01, 2), high)  # for the margin note below
    out["offensive"] = {"model": "combined_offensive", "low": low, "high": high, "targets": t,
                        "rule": "max pooled auto-decided s.t. per-language precision >= 0.80 and "
                                "wrongly cleared <= 10% (Tamil/Tanglish and English separately)",
                        "previous": {"low": 0.17, "high": 0.87, "replaced": "2026-12-16",
                                     "reason": "pooled rule; cleared 10.5% of English dev offensive comments"},
                        "dev": band_report(p, y, low, high, t["positive"], t["negative"]),
                        "dev_by_language": {l: band_report(p[lang == l], y[lang == l], low, high,
                                                           t["positive"], t["negative"]) for l in np.unique(lang)}}
    sections.append(md_block("Offensive, all dev (Tamil + English)", out["offensive"]["dev"], low, high,
                             t["positive"], t["negative"]))
    for l, r in out["offensive"]["dev_by_language"].items():
        sections.append(md_block(f"Offensive, {l} dev only", r, low, high, t["positive"], t["negative"]))

    p, y = spam_oof()
    t = TARGETS["spam"]
    slow, shigh = choose(p, y, t["precision"], t["max_missed"])
    out["spam"] = {"model": "spam", "low": slow, "high": shigh, "targets": t,
                   "dev": band_report(p, y, slow, shigh, t["positive"], t["negative"])}
    sections.append(md_block("Spam, held-out leave-one-video-out probabilities", out["spam"]["dev"], slow, shigh,
                             t["positive"], t["negative"]))

    import hashlib
    out["model_sha256"] = {n: hashlib.sha256((MODELS / f"{n}.joblib").read_bytes()).hexdigest()
                           for n in ("combined_offensive", "spam")}
    THRESHOLDS.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")

    section = "\n".join([
        "<!-- THRESHOLDS:START (written by scripts/tune_thresholds.py) -->",
        "## 9. Analyzer decision thresholds (dev only)",
        "",
        "Chosen on dev data only; no test data used. Between `low` and `high` is the uncertain band "
        "(Gemini, else human review).",
        "",
        "- **Offensive:** maximise pooled dev auto-decided %, subject to, for Tamil/Tanglish **and** English "
        "separately, OFFENSIVE precision of auto-flagged comments ≥ 0.80 and wrongly cleared ≤ 10% of all "
        "genuinely offensive comments in that language's dev set (sweep and chart: §10). Applied 2026-12-16; "
        "it replaces 0.17 / 0.87 from a pooled rule, which cleared 10.5% of English dev offensive comments.",
        "- **Spam:** `high` = smallest threshold with precision ≥ 0.95; `low` = largest threshold that "
        "auto-clears at most 5% of spam (verification: §11).",
        "",
        "| Model | Precision target | Max auto-cleared positives | low | high |", "|---|---|---|---|---|",
        f"| combined_offensive | {TARGETS['offensive']['precision']} | {TARGETS['offensive']['max_missed']:.0%} | "
        f"{out['offensive']['low']} | {out['offensive']['high']} |",
        f"| spam | {TARGETS['spam']['precision']} | {TARGETS['spam']['max_missed']:.0%} | {slow} | {shigh} |",
        "",
        "Spam has no dev split: its probabilities are out-of-fold leave-one-video-out predictions "
        "(duplicate groups kept out of training), with the saved model's parameters.",
        "",
        "### Margin to the limits (limitation)",
        "",
        "The offensive thresholds sit on the limits by construction. Margins in dev comments, with 95% "
        "Wilson intervals:",
        "",
        *margin_table(om),
        "",
        "**English dev margin is thin.** English dev has only "
        f"{om['English']['positives']} offensive comments, so each one is "
        f"{100 / om['English']['positives']:.2f} percentage points of the wrongly-cleared share. Moving "
        f"`low` from {low} to {round(low + 0.01, 2)} alone takes English from "
        f"{om['English']['missed']:.1%} to "
        f"{next_low_missed['English']['missed']:.1%}, over the limit. "
        "The confidence intervals cross both limits for both languages, so on new comments either limit can be "
        "exceeded. Treat 0.80 / 10% as dev targets, not guarantees, and re-check them on real labelled "
        "creator comments.",
        "",
        *sections,
        "<!-- THRESHOLDS:END -->",
    ])
    path = ROOT / "ML_RESULTS.md"
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(r"<!-- THRESHOLDS:START.*?<!-- THRESHOLDS:END -->", re.S)
    text = pattern.sub(lambda _: section, text) if pattern.search(text) else text.rstrip() + "\n\n" + section + "\n"
    path.write_text(text, encoding="utf-8")
    print(json.dumps({k: {kk: out[k][kk] for kk in ("low", "high")} for k in ("offensive", "spam")}, indent=2))
    print(section)


if __name__ == "__main__":
    main()
