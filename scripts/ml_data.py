"""Load the three raw datasets straight from their zip archives.

Every loader returns a DataFrame with at least:
    id, split, text, original_label, label
where ``label`` is the approved mapping from DATASET_REPORT.md §4
(None = excluded from training/evaluation).
"""
import io
import sys
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from ml.text import normalise  # noqa: E402

RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
TAMIL_ZIP = RAW / "dravidiancodemix" / "DravidianCodeMix-2020.zip"
OLID_ZIP = RAW / "olid" / "olid.zip"
SPAM_ZIP = RAW / "youtube_spam" / "youtube+spam+collection.zip"

TAMIL_MAP = {
    "Not_offensive": "NOT_OFFENSIVE",
    "Offensive_Untargetede": "OFFENSIVE",
    "Offensive_Targeted_Insult_Group": "OFFENSIVE",
    "Offensive_Targeted_Insult_Individual": "OFFENSIVE",
    "Offensive_Targeted_Insult_Other": "OFFENSIVE",
    "not-Tamil": None,  # excluded, never treated as non-offensive
}
OLID_MAP = {"NOT": "NOT_OFFENSIVE", "OFF": "OFFENSIVE"}
SPAM_MAP = {0: "NOT_SPAM", 1: "SPAM"}


def dup_key(text: str) -> str:
    """Key used to decide whether two comments are 'the same' comment."""
    return " ".join(str(text).casefold().split())


def load_tamil() -> pd.DataFrame:
    frames = []
    with zipfile.ZipFile(TAMIL_ZIP) as z:
        for split in ("train", "dev", "test"):
            raw = z.read(f"DravidianCodeMix/tamil_offensive_full_{split}.csv").decode("utf-8")
            rows = []
            # Lines are "comment<TAB>label<TAB>"; parse by hand because comments contain quotes.
            for i, line in enumerate(raw.split("\n")):
                if not line.strip():
                    continue
                parts = line.rstrip("\r").split("\t")
                rows.append({"id": f"ta-{split}-{i:05d}", "split": split,
                             "text": parts[0], "original_label": parts[1].strip()})
            frames.append(pd.DataFrame(rows))
    df = pd.concat(frames, ignore_index=True)
    df["label"] = df["original_label"].map(TAMIL_MAP)
    df["text_norm"] = df["text"].map(normalise)
    return df


def load_olid() -> pd.DataFrame:
    with zipfile.ZipFile(OLID_ZIP) as z:
        train = pd.read_csv(io.BytesIO(z.read("olid-training-v1.0.tsv")), sep="\t",
                            dtype={"id": str}, keep_default_na=False, quoting=3)
        test = pd.read_csv(io.BytesIO(z.read("testset-levela.tsv")), sep="\t",
                           dtype={"id": str}, keep_default_na=False, quoting=3)
        gold = pd.read_csv(io.BytesIO(z.read("labels-levela.csv")), header=None,
                           names=["id", "subtask_a"], dtype=str)
    train = train[["id", "tweet", "subtask_a"]].assign(split="train")
    test = test.merge(gold, on="id", how="left", validate="one_to_one").assign(split="test")
    df = pd.concat([train, test], ignore_index=True)
    df = df.rename(columns={"tweet": "text", "subtask_a": "original_label"})
    df["id"] = "olid-" + df["id"]
    df["label"] = df["original_label"].map(OLID_MAP)
    df["text_norm"] = df["text"].map(lambda t: normalise(t, olid=True))
    return df[["id", "split", "text", "text_norm", "original_label", "label"]]


def load_olid_gold_alignment() -> dict:
    """Raw ID checks between testset-levela.tsv and labels-levela.csv."""
    with zipfile.ZipFile(OLID_ZIP) as z:
        test = pd.read_csv(io.BytesIO(z.read("testset-levela.tsv")), sep="\t",
                           dtype={"id": str}, keep_default_na=False, quoting=3)
        gold = pd.read_csv(io.BytesIO(z.read("labels-levela.csv")), header=None,
                           names=["id", "label"], dtype=str)
    return {
        "test_rows": len(test), "gold_rows": len(gold),
        "test_ids_unique": test["id"].is_unique, "gold_ids_unique": gold["id"].is_unique,
        "same_id_set": set(test["id"]) == set(gold["id"]),
        "same_order": test["id"].tolist() == gold["id"].tolist(),
        "gold_labels": sorted(gold["label"].unique()),
    }


def load_spam() -> pd.DataFrame:
    frames = []
    with zipfile.ZipFile(SPAM_ZIP) as z:
        for name in sorted(n for n in z.namelist() if n.startswith("Youtube") and n.endswith(".csv")):
            d = pd.read_csv(io.BytesIO(z.read(name)), dtype={"COMMENT_ID": str}, keep_default_na=False)
            d["video"] = name.split("-")[1].removesuffix(".csv")
            frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={"COMMENT_ID": "comment_id", "CONTENT": "text", "CLASS": "original_label"})
    df["id"] = "yt-" + df["video"] + "-" + df.index.astype(str).str.zfill(4)
    df["split"] = "lovo"  # leave-one-video-out; no fixed split
    df["label"] = df["original_label"].map(SPAM_MAP)
    df["text_norm"] = df["text"].map(normalise)
    # Duplicate group: comments identical after normalisation + case/space folding
    # (so copies that differ only in a link or @mention are grouped too).
    df["dup_group"] = df["text_norm"].map(dup_key).factorize()[0]
    return df[["id", "comment_id", "video", "split", "text", "text_norm",
               "original_label", "label", "dup_group"]]
