import zipfile
import pandas as pd

zip_path = "data/raw/olid/archive (2).zip"

with zipfile.ZipFile(zip_path, "r") as archive:
    train = pd.read_csv(
        archive.open("olid-training-v1.0.tsv"),
        sep="\t"
    )

    print("OLID TRAINING DATA")
    print("Rows:", len(train))
    print("Columns:", list(train.columns))
    print("\nLevel A label counts:")
    print(train["subtask_a"].value_counts().to_string())

    test = pd.read_csv(
        archive.open("testset-levela.tsv"),
        sep="\t"
    )

    labels = pd.read_csv(
    archive.open("labels-levela.csv"),
    header=None,
    names=["id", "label"]
)
    print("\nCorrected gold-label rows:", len(labels))
    print(labels["label"].value_counts().to_string())

    print("\nOLID TEST DATA")
    print("Test rows:", len(test))
    print("Test columns:", list(test.columns))
    print("Gold-label rows:", len(labels))
    print("Gold-label columns:", list(labels.columns))
    print("\nGold-label counts:")
    print(labels.iloc[:, -1].value_counts().to_string())