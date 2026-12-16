"""Write normalised, label-mapped datasets to data/processed/.

Columns kept in every file: id, split, text (original), text_norm,
original_label (as in the source), label (approved mapping; empty = excluded).

- Tamil: official train/dev/test kept as-is.
- OLID: official test kept as-is. Train has no official dev set, so a stratified
  10% dev split is carved out of train (seed 42), keeping duplicate texts together.
- Spam: three rows that repeat an existing COMMENT_ID (same video, text, label)
  are dropped. ``dup_group`` marks comments that are identical after normalisation.

Run from the repo root:  py -X utf8 scripts/prepare_data.py
"""
from sklearn.model_selection import StratifiedGroupKFold

from ml_data import PROCESSED, dup_key, load_olid, load_spam, load_tamil

SEED = 42


def main():
    PROCESSED.mkdir(parents=True, exist_ok=True)

    tamil = load_tamil()
    tamil.to_csv(PROCESSED / "tamil_offensive.csv", index=False, encoding="utf-8")

    olid = load_olid()
    train_idx = olid.index[olid["split"] == "train"]
    train = olid.loc[train_idx]
    groups = train["text_norm"].map(dup_key)
    sgkf = StratifiedGroupKFold(n_splits=10, shuffle=True, random_state=SEED)
    _, dev_pos = next(sgkf.split(train, train["label"], groups))
    olid.loc[train_idx[dev_pos], "split"] = "dev"
    olid.to_csv(PROCESSED / "olid_offensive.csv", index=False, encoding="utf-8")

    spam = load_spam()
    before = len(spam)
    spam = spam.drop_duplicates(subset=["comment_id", "text", "original_label"])
    spam.to_csv(PROCESSED / "youtube_spam.csv", index=False, encoding="utf-8")

    for name, df in [("tamil", tamil), ("olid", olid)]:
        print(f"{name}:\n{df.groupby(['split', 'label'], dropna=False).size().unstack()}\n")
    print(f"spam: {len(spam)} rows ({before - len(spam)} duplicate-ID rows dropped), "
          f"{spam['dup_group'].nunique()} duplicate groups")
    print(f"\nWritten to {PROCESSED}")


if __name__ == "__main__":
    main()
