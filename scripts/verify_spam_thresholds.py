"""Verify the spam threshold selection (leakage checks + unbiased nested estimate).

1. Fold checks: every out-of-fold (OOF) probability used by tune_thresholds.py comes from a
   model whose training data excludes the held-out video, every comment in it, and every
   duplicate group that appears in it.
2. Nested estimate: for each held-out video V, using ONLY the other four videos:
     a. choose model parameters by inner leave-one-video-out,
     b. compute inner OOF probabilities with those parameters,
     c. choose thresholds on them with the same rule as tune_thresholds.py,
   then fit on the four videos (minus V's duplicate groups) and score V once.
   Pooled over the five held-out videos, this estimates how the threshold rule performs on an
   unseen video, without any choice being made on that video.
Writes ML_RESULTS.md §11 and data/processed/spam_threshold_check.json.
Run from the repo root:  py -X utf8 scripts/verify_spam_thresholds.py
"""
import json
import re

import numpy as np
import pandas as pd

from ml_data import PROCESSED, ROOT
from train_eval import CHAR_GRID, grid_search, lovo_splits, make_pipeline
from tune_thresholds import MODELS, TARGETS, THRESHOLDS, band_report, choose

T = TARGETS["spam"]


def check_folds(df, videos) -> list[dict]:
    rows = []
    for v, tr, te in lovo_splits(df, videos):
        rows.append({
            "video": v,
            "held_out_video_in_train": bool((tr["video"] == v).any()),
            "shared_comment_ids": len(set(tr["id"]) & set(te["id"])),
            "shared_duplicate_groups": len(set(tr["dup_group"]) & set(te["dup_group"])),
            "shared_normalised_texts": len(set(tr["text_norm"].str.casefold()) & set(te["text_norm"].str.casefold())),
        })
        assert not rows[-1]["held_out_video_in_train"]
        assert rows[-1]["shared_comment_ids"] == 0 and rows[-1]["shared_duplicate_groups"] == 0
    return rows


def oof(df, videos, params) -> pd.Series:
    p = pd.Series(np.nan, index=df.index[df["video"].isin(videos)])
    for _, tr, te in lovo_splits(df, videos):
        m = make_pipeline(params).fit(tr["text_norm"], tr["label"])
        p[te.index] = m.predict_proba(te["text_norm"])[:, list(m.classes_).index("SPAM")]
    return p


def inner_params(df, videos) -> dict:
    scores = np.zeros(len(CHAR_GRID))
    for _, tr, va in lovo_splits(df, videos):
        _, rows = grid_search(CHAR_GRID, [tr], [va])
        scores += [r["dev_macro_f1"] for r in rows]
    return CHAR_GRID[int(np.argmax(scores))]


def main():
    df = pd.read_csv(PROCESSED / "youtube_spam.csv", keep_default_na=False)
    videos = sorted(df["video"].unique())
    folds = check_folds(df, videos)
    applied = json.loads(THRESHOLDS.read_text(encoding="utf-8"))["spam"]
    saved_params = json.loads((MODELS / "spam.json").read_text(encoding="utf-8"))["params"]

    outer, p_all, y_all, band_all = [], [], [], []
    for v in videos:
        inner = [u for u in videos if u != v]
        params = inner_params(df, inner)
        ip = oof(df, inner, params)
        iy = (df.loc[ip.index, "label"] == "SPAM").to_numpy()
        low, high = choose(ip.to_numpy(), iy, T["precision"], T["max_missed"])
        _, tr, te = next(iter(lovo_splits(df, [v] + inner)))
        m = make_pipeline(params).fit(tr["text_norm"], tr["label"])
        p = m.predict_proba(te["text_norm"])[:, list(m.classes_).index("SPAM")]
        y = (te["label"] == "SPAM").to_numpy()
        r = band_report(p, y, low, high, "SPAM", "NOT_SPAM")
        outer.append({"video": v, "params": {**params, "ngram_range": list(params["ngram_range"])},
                      "low": low, "high": high, "report": r})
        p_all.append(p)
        y_all.append(y)
        band_all.append(np.where(p >= high, 1, np.where(p <= low, -1, 0)))
        print(f"{v}: params={params} thresholds {low}/{high} auto={1 - r['uncertain_share']:.1%} "
              f"spam P={r['per_class']['SPAM']['precision']:.3f} missed={r['positives']['auto_cleared']}")

    y, b = np.concatenate(y_all), np.concatenate(band_all)
    pos = y.sum()
    pooled = {
        "n": int(len(y)), "auto": float((b != 0).mean()),
        "spam_precision": float(y[b == 1].mean()), "spam_auto_flagged": float((y & (b == 1)).sum() / pos),
        "spam_missed": float((y & (b == -1)).sum() / pos),
        "not_spam_precision": float((~y[b == -1]).mean()),
    }
    in_sample = json.loads(THRESHOLDS.read_text(encoding="utf-8"))["spam"]["dev"]

    fold_rows = [f"| {f['video']} | no | {f['shared_comment_ids']} | {f['shared_duplicate_groups']} | "
                 f"{f['shared_normalised_texts']} |" for f in folds]
    outer_rows = [f"| {o['video']} | `{o['params']['analyzer']}` {tuple(o['params']['ngram_range'])}, C={o['params']['C']} | "
                  f"{o['low']} / {o['high']} | {1 - o['report']['uncertain_share']:.1%} | "
                  f"{o['report']['per_class']['SPAM']['precision']:.3f} | "
                  f"{o['report']['positives']['auto_cleared'] / o['report']['positives']['total']:.1%} |"
                  for o in outer]
    ins_missed = in_sample["positives"]["auto_cleared"] / in_sample["positives"]["total"]
    section = "\n".join([
        "<!-- SPAMCHECK:START (written by scripts/verify_spam_thresholds.py) -->",
        "## 11. Spam threshold selection: verification",
        "",
        "**How the applied spam thresholds were chosen (§9).** Spam has no dev split. `tune_thresholds.py` "
        "takes the saved model's parameters, refits on 4 videos and predicts the 5th (5 folds), and chooses "
        "thresholds on these out-of-fold probabilities: precision ≥ 0.95, ≤ 5% of spam auto-cleared.",
        "",
        "**Fold checks (asserted).** In every fold the held-out video, its comments and its duplicate groups "
        "are absent from training:",
        "",
        "| Held-out video | Video in train | Shared comment IDs | Shared duplicate groups | Shared normalised texts |",
        "|---|---|---|---|---|",
        *fold_rows,
        "",
        "Shared normalised texts can only be 0 here, because duplicate groups are defined on normalised text.",
        "",
        "**Leakage found, and its size.** There is no test-set leakage (spam has no test set; nothing in a "
        "held-out video is trained on). But two choices reuse the same five folds, so the §9 spam figures are "
        "optimistic:",
        "",
        f"1. The saved parameters ({saved_params['analyzer']} {tuple(saved_params['ngram_range'])}, "
        f"C={saved_params['C']}) were chosen by leave-one-video-out over all five videos, i.e. on the same "
        "folds that then produce the threshold-selection probabilities.",
        "2. The thresholds were chosen **and** scored on the same out-of-fold probabilities.",
        "",
        "**Unbiased nested estimate.** For each held-out video, parameters (inner leave-one-video-out) and "
        "thresholds (inner out-of-fold probabilities, same rule) are chosen on the other four videos only, "
        "then applied once to the held-out video:",
        "",
        "| Held-out video | Params (inner) | low / high (inner) | Auto-decided | SPAM precision | Spam auto-cleared |",
        "|---|---|---|---|---|---|",
        *outer_rows,
        "",
        "| Estimate | Auto-decided | SPAM precision | Spam auto-flagged | Spam auto-cleared |",
        "|---|---|---|---|---|",
        f"| §9 (in-sample, applied {applied['low']} / {applied['high']}) | {1 - in_sample['uncertain_share']:.1%} | "
        f"{in_sample['per_class']['SPAM']['precision']:.3f} | "
        f"{in_sample['positives']['auto_flagged'] / in_sample['positives']['total']:.1%} | {ins_missed:.1%} |",
        f"| Nested (unseen video) | {pooled['auto']:.1%} | {pooled['spam_precision']:.3f} | "
        f"{pooled['spam_auto_flagged']:.1%} | {pooled['spam_missed']:.1%} |",
        "",
        "**Limitations.**",
        "- Five videos only, all 2013–15 music videos; thresholds vary by fold (table above), so they are not "
        "precise to 0.01.",
        "- The deployed model is fitted on all five videos; out-of-fold models saw four. Its probabilities may "
        "be slightly more confident than those the thresholds were chosen on.",
        "- Duplicate comments within a video each count in threshold selection (weighted by copies).",
        "- Modern YouTube spam (scam links, impersonation, bots) is not in this data.",
        "<!-- SPAMCHECK:END -->",
    ])
    path = ROOT / "ML_RESULTS.md"
    text = path.read_text(encoding="utf-8")
    pat = re.compile(r"<!-- SPAMCHECK:START.*?<!-- SPAMCHECK:END -->", re.S)
    text = pat.sub(lambda _: section, text) if pat.search(text) else text.rstrip() + "\n\n" + section + "\n"
    path.write_text(text, encoding="utf-8")
    (PROCESSED / "spam_threshold_check.json").write_text(
        json.dumps({"folds": folds, "outer": outer, "pooled_nested": pooled}, indent=2), encoding="utf-8")
    print(section)


if __name__ == "__main__":
    main()
