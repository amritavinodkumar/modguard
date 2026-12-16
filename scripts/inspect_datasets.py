
import zipfile
import pandas as pd

zip_path = "data/raw/dravidiancodemix/DravidianCodeMix-2020.zip"

files = [
    "tamil_offensive_full_train.csv",
    "tamil_offensive_full_dev.csv",
    "tamil_offensive_full_test.csv"
]

with zipfile.ZipFile(zip_path, "r") as archive:

    for filename in files:
        path = f"DravidianCodeMix/{filename}"

        with archive.open(path) as file:
            df = pd.read_csv(
                file,
                sep="\t",
                header=None,
                usecols=[0, 1],
                names=["comment", "label"],
                encoding="utf-8"
            )

        print(f"\n{'=' * 40}")
        print(filename)
        print("=" * 40)

        print("Total rows:", len(df))
        print("\nLabel counts:")
        print(df["label"].value_counts().to_string())
