"""Build the frozen hybrid-vs-Gemini evaluation set (PREVIOUSLY INSPECTED data, not an independent test).

Sources and prior exposure (see EVAL_RESULTS.md §1):
  - Tamil/Tanglish: 150 from the official DravidianCodeMix TEST split. Never trained or tuned on, but
    already scored and inspected in ML_RESULTS.md. `not-Tamil` rows excluded (no offensive label).
  - English: 100 from the official OLID TEST split (same exposure as above).
  - Spam: 50 from the YouTube Spam Collection. ALL spam comments were used to train the deployed spam
    model and to choose its thresholds, so these are training data for the hybrid's spam model.
Test rows whose normalised text also occurs in that dataset's train/dev split are excluded.
Stratified sampling with a fixed seed:
  - Tamil by original 6-way label (5 used), proportional, largest remainder.
  - OLID by label, proportional.
  - Spam: 5 per (video, label) cell, at most one comment per duplicate group.
Writes data/processed/eval_set.csv (gitignored) and data/processed/eval_set_manifest.json.
Run from the repo root:  py -X utf8 scripts/eval_build_set.py
"""
import hashlib
import json

import numpy as np
import pandas as pd

from ml_data import PROCESSED, dup_key

SEED = 20261217
N_TAMIL, N_OLID, N_SPAM = 150, 100, 50
EVAL_TYPE = "previously_inspected"  # NOT an untouched independent test set


def proportional(df: pd.DataFrame, by: str, n: int, rng: np.random.Generator) -> pd.DataFrame:
    counts = df[by].value_counts().sort_index()
    exact = counts / counts.sum() * n
    alloc = np.floor(exact).astype(int)
    for k in (exact - alloc).sort_values(ascending=False).index[: n - alloc.sum()]:
        alloc[k] += 1
    parts = [df[df[by] == k].sample(int(alloc[k]), random_state=int(rng.integers(1 << 31))) for k in counts.index]
    return pd.concat(parts)


def not_in_train(test: pd.DataFrame, seen: pd.DataFrame) -> pd.DataFrame:
    keys = set(seen["text_norm"].map(dup_key))
    return test[~test["text_norm"].map(dup_key).isin(keys)]


def main():
    rng = np.random.default_rng(SEED)

    ta = pd.read_csv(PROCESSED / "tamil_offensive.csv", keep_default_na=False)
    ta_pool = not_in_train(ta[(ta["split"] == "test") & (ta["label"] != "")], ta[ta["split"].isin(["train", "dev"])])
    ta_s = proportional(ta_pool, "original_label", N_TAMIL, rng)
    ta_s = ta_s.assign(group="Tamil/Tanglish", task="offensive", source_dataset="DravidianCodeMix-2020 (Tamil)",
                       prior_exposure="official test split: never trained/tuned on; scored and inspected in ML_RESULTS.md",
                       gold=np.where(ta_s["label"] == "OFFENSIVE", "offensive", "non-offensive"))

    en = pd.read_csv(PROCESSED / "olid_offensive.csv", keep_default_na=False)
    en_pool = not_in_train(en[en["split"] == "test"], en[en["split"].isin(["train", "dev"])])
    en_s = proportional(en_pool, "label", N_OLID, rng)
    en_s = en_s.assign(group="English", task="offensive", source_dataset="OLID v1.0 Level A",
                       prior_exposure="official test split: never trained/tuned on; scored and inspected in ML_RESULTS.md",
                       gold=np.where(en_s["label"] == "OFFENSIVE", "offensive", "non-offensive"))

    sp = pd.read_csv(PROCESSED / "youtube_spam.csv", keep_default_na=False)
    sp_pool = sp.sample(frac=1, random_state=SEED).drop_duplicates("dup_group")
    cells = sorted(sp_pool.groupby(["video", "label"]).groups)
    per_cell = N_SPAM // len(cells)
    sp_s = pd.concat([sp_pool[(sp_pool["video"] == v) & (sp_pool["label"] == l)]
                      .sample(per_cell, random_state=int(rng.integers(1 << 31))) for v, l in cells])
    sp_s = sp_s.assign(group="Spam", task="spam", source_dataset="YouTube Spam Collection",
                       prior_exposure="TRAINING DATA of the deployed spam model (trained on all 5 videos) and used "
                                      "for its threshold selection",
                       gold=np.where(sp_s["label"] == "SPAM", "spam", "ham"))

    cols = ["eval_id", "group", "task", "text", "gold", "original_label", "source_dataset", "source_id",
            "source_split", "prior_exposure", "evaluation_type"]
    out = []
    for prefix, df in (("ta", ta_s), ("en", en_s), ("sp", sp_s)):
        df = df.sort_values("id").reset_index(drop=True)
        df["eval_id"] = [f"{prefix}-{i:03d}" for i in range(len(df))]
        df["source_id"], df["source_split"] = df["id"], df["split"]
        df["original_label"] = df["original_label"].astype(str)
        df["evaluation_type"] = EVAL_TYPE
        out.append(df[cols])
    ev = pd.concat(out, ignore_index=True)
    assert len(ev) == N_TAMIL + N_OLID + N_SPAM and ev["eval_id"].is_unique and ev["source_id"].is_unique

    path = PROCESSED / "eval_set.csv"
    ev.to_csv(path, index=False, encoding="utf-8")
    manifest = {
        "evaluation_type": EVAL_TYPE, "seed": SEED, "rows": len(ev),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "counts": {g: d["gold"].value_counts().to_dict() for g, d in ev.groupby("group")},
        "original_label_counts": {g: d["original_label"].value_counts().to_dict() for g, d in ev.groupby("group")},
        "pool_sizes": {"Tamil/Tanglish": len(ta_pool), "English": len(en_pool), "Spam": len(sp_pool)},
        "excluded_test_rows_seen_in_train_or_dev": {
            "Tamil/Tanglish": int(((ta["split"] == "test") & (ta["label"] != "")).sum() - len(ta_pool)),
            "English": int((en["split"] == "test").sum() - len(en_pool))},
    }
    (PROCESSED / "eval_set_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in manifest.items() if k != "sha256"}, indent=2))


if __name__ == "__main__":
    main()
