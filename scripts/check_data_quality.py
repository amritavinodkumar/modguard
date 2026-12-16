"""Data quality checks from DATASET_REPORT.md §6.

Prints a report and writes data/processed/quality_report.json.
Run from the repo root:  py -X utf8 scripts/check_data_quality.py
"""
import json
import re
from itertools import combinations

import pandas as pd

from ml_data import PROCESSED, dup_key, load_olid, load_olid_gold_alignment, load_spam, load_tamil

TAMIL_CHAR = re.compile(r"[஀-௿]")


def empty_mask(s: pd.Series) -> pd.Series:
    return s.isna() | (s.astype(str).str.strip() == "")


def dup_stats(df: pd.DataFrame, group_col: str, key_col: str) -> dict:
    """Within-group duplicates, cross-group overlaps and label conflicts."""
    out = {"within": {}, "across": {}}
    keys = {g: set(d[key_col]) for g, d in df.groupby(group_col)}
    for g, d in df.groupby(group_col):
        dupe_rows = d[key_col].duplicated(keep=False)
        conflicts = d[dupe_rows].groupby(key_col)["original_label"].nunique()
        out["within"][g] = {
            "rows": len(d),
            "rows_in_duplicate_sets": int(dupe_rows.sum()),
            "extra_copies": int(d[key_col].duplicated().sum()),
            "duplicate_sets_with_conflicting_labels": int((conflicts > 1).sum()),
        }
    for a, b in combinations(sorted(keys), 2):
        shared = keys[a] & keys[b]
        sub = df[df[key_col].isin(shared)]
        conflict = sub.groupby(key_col)["label"].nunique()
        out["across"][f"{a}~{b}"] = {
            "shared_texts": len(shared),
            f"{b}_rows_affected": int(df[(df[group_col] == b) & df[key_col].isin(shared)].shape[0]),
            "shared_texts_with_conflicting_mapped_labels": int((conflict > 1).sum()),
        }
    return out


def check_tamil() -> dict:
    df = load_tamil()
    df["key_raw"] = df["text"].map(dup_key)
    df["key_norm"] = df["text_norm"].map(dup_key)
    labels_by_split = {s: sorted(d["original_label"].unique()) for s, d in df.groupby("split")}
    nt = df[df["original_label"] == "not-Tamil"]
    has_tamil = nt["text"].str.contains(TAMIL_CHAR)
    return {
        "ids_unique": df["id"].is_unique,
        "rows_per_split": df["split"].value_counts().to_dict(),
        "missing_or_empty_text": int(empty_mask(df["text"]).sum()),
        "missing_label": int(empty_mask(df["original_label"]).sum()),
        "label_sets_identical_across_splits": len({tuple(v) for v in labels_by_split.values()}) == 1,
        "labels_by_split": labels_by_split,
        "unmapped_labels": sorted(set(df["original_label"]) - {k for k in
                                  ["Not_offensive", "Offensive_Untargetede", "Offensive_Targeted_Insult_Group",
                                   "Offensive_Targeted_Insult_Individual", "Offensive_Targeted_Insult_Other",
                                   "not-Tamil"]}),
        "counts_by_split": df.groupby(["split", "original_label"]).size().unstack(0).fillna(0).astype(int).to_dict(),
        "duplicates_exact": dup_stats(df, "split", "key_raw"),
        "duplicates_normalised": dup_stats(df, "split", "key_norm"),
        "not_tamil": {
            "rows_per_split": nt["split"].value_counts().to_dict(),
            "share_containing_tamil_script": round(float(has_tamil.mean()), 3),
            "sample": nt.sample(8, random_state=0)["text"].str.slice(0, 90).tolist(),
        },
    }


def check_olid() -> dict:
    df = load_olid()
    df["key_raw"] = df["text"].map(dup_key)
    df["key_norm"] = df["text_norm"].map(dup_key)
    return {
        "test_gold_alignment": load_olid_gold_alignment(),
        "ids_unique": df["id"].is_unique,
        "rows_per_split": df["split"].value_counts().to_dict(),
        "missing_or_empty_text": int(empty_mask(df["text"]).sum()),
        "missing_label": int(empty_mask(df["original_label"]).sum()),
        "labels_by_split": {s: d["original_label"].value_counts().to_dict() for s, d in df.groupby("split")},
        "unmapped_labels": int(df["label"].isna().sum()),
        "duplicates_exact": dup_stats(df, "split", "key_raw"),
        "duplicates_normalised": dup_stats(df, "split", "key_norm"),
        "empty_after_normalisation": int((df["text_norm"].str.replace(r"@user|<url>", "", regex=True)
                                          .str.strip() == "").sum()),
    }


def check_spam() -> dict:
    df = load_spam()
    df["key_raw"] = df["text"].map(dup_key)
    groups = df.groupby("dup_group")
    multi_video = groups["video"].nunique()
    conflict = groups["original_label"].nunique()
    return {
        "comment_ids_unique": df["comment_id"].is_unique,
        "duplicate_comment_ids": int(df["comment_id"].duplicated().sum()),
        "rows_per_video": df["video"].value_counts().sort_index().to_dict(),
        "missing_or_empty_text": int(empty_mask(df["text"]).sum()),
        "labels": df["original_label"].value_counts().to_dict(),
        "labels_valid": bool(df["original_label"].isin([0, 1]).all()),
        "labels_by_video": df.groupby(["video", "label"]).size().unstack().to_dict(),
        "duplicates_exact_by_video": dup_stats(df, "video", "key_raw")["within"],
        "dup_groups": {
            "rows": len(df),
            "groups": int(df["dup_group"].nunique()),
            "groups_with_2plus_rows": int((groups.size() > 1).sum()),
            "rows_in_2plus_groups": int(groups.size()[groups.size() > 1].sum()),
            "groups_spanning_2plus_videos": int((multi_video > 1).sum()),
            "rows_in_cross_video_groups": int(df["dup_group"].isin(multi_video[multi_video > 1].index).sum()),
            "groups_with_conflicting_labels": int((conflict > 1).sum()),
        },
    }


def main():
    report = {"tamil": check_tamil(), "olid": check_olid(), "spam": check_spam()}
    PROCESSED.mkdir(parents=True, exist_ok=True)
    out = PROCESSED / "quality_report.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    print(f"\nWritten: {out}")


if __name__ == "__main__":
    main()
