import zipfile
import pandas as pd

zip_path = "data/raw/youtube_spam/youtube+spam+collection.zip"

with zipfile.ZipFile(zip_path, "r") as archive:

    files = [
        name for name in archive.namelist()
        if name.startswith("Youtube") and name.endswith(".csv")
    ]

    total_rows = 0

    for filename in files:
        df = pd.read_csv(archive.open(filename))

        print(f"\n{filename}")
        print("Rows:", len(df))
        print("Columns:", list(df.columns))
        print("Labels:")
        print(df.iloc[:, -1].value_counts().to_string())

        total_rows += len(df)

    print("\nTOTAL ROWS:", total_rows)