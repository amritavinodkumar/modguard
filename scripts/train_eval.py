"""Train and evaluate the ML milestone models; write ML_RESULTS.md.

Model: TfidfVectorizer (character n-grams) + LogisticRegression(class_weight="balanced").

Protocol (no test data is used for any choice):
- Tamil/Tanglish: grid search on the official dev set -> fit on train -> evaluate once on test.
- English (OLID): grid search on the dev split carved from train (prepare_data.py)
  -> fit on train (dev held out) -> evaluate once on the official test set.
- Combined Tamil+English: grid search on both dev sets (mean of the two macro-F1s)
  -> fit on both train sets -> evaluate on each language's test set.
- Spam: nested leave-one-video-out. For each held-out video, the grid is searched with
  inner leave-one-video-out on the other four; any duplicate group that appears in the
  held-out video is removed from training, so no duplicate group crosses train/test.
- A word n-gram run on dev is reported for comparison only (DEBT #3); it is never deployed.

Run from the repo root (after prepare_data.py):  py -X utf8 scripts/train_eval.py
"""
import json
import sys
import time
from itertools import product

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from sklearn.pipeline import Pipeline

from ml_data import PROCESSED, ROOT, dup_key

MODELS = ROOT / "backend" / "ml" / "models"
SEED = 42

CHAR_GRID = [
    {"analyzer": a, "ngram_range": n, "C": c}
    for a, n, c in product(["char_wb", "char"], [(1, 3), (2, 5)], [0.3, 1.0, 3.0, 10.0])
]
WORD_GRID = [{"analyzer": "word", "ngram_range": (1, 2), "C": c} for c in [0.3, 1.0, 3.0, 10.0]]


def make_pipeline(p: dict) -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(analyzer=p["analyzer"], ngram_range=p["ngram_range"],
                                  sublinear_tf=True, min_df=2, lowercase=True)),
        ("clf", LogisticRegression(C=p["C"], class_weight="balanced", solver="liblinear",
                                   max_iter=2000, random_state=SEED)),
    ])


def grid_search(grid, train_sets, dev_sets):
    """Return (best_params, rows). Score = mean macro-F1 over the given dev sets.

    The vectoriser is fitted once per (analyzer, ngram_range) and reused across C values.
    """
    X_tr = pd.concat([d["text_norm"] for d in train_sets])
    y_tr = pd.concat([d["label"] for d in train_sets])
    rows, cache = [], {}
    for p in grid:
        key = (p["analyzer"], p["ngram_range"])
        if key not in cache:
            vec = make_pipeline(p).named_steps["tfidf"]
            cache = {key: (vec, vec.fit_transform(X_tr))}
        vec, Xm = cache[key]
        clf = make_pipeline(p).named_steps["clf"].fit(Xm, y_tr)
        scores = [f1_score(d["label"], clf.predict(vec.transform(d["text_norm"])), average="macro")
                  for d in dev_sets]
        rows.append({**p, "dev_macro_f1": float(np.mean(scores)), "per_dev": scores})
    best = max(rows, key=lambda r: r["dev_macro_f1"])
    return {k: best[k] for k in ("analyzer", "ngram_range", "C")}, rows


def evaluate(y_true, y_pred, labels) -> dict:
    rep = classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0)
    return {
        "n": int(len(y_true)),
        "macro_f1": rep["macro avg"]["f1-score"],
        "accuracy": rep["accuracy"] if "accuracy" in rep else float(np.mean(np.array(y_true) == np.array(y_pred))),
        "per_class": {l: {k: rep[l][k] for k in ("precision", "recall", "f1-score", "support")} for l in labels},
        "confusion": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
        "labels": labels,
    }


def save_model(name, pipe, params, meta):
    MODELS.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, MODELS / f"{name}.joblib")
    (MODELS / f"{name}.json").write_text(json.dumps({
        "name": name, "params": {**params, "ngram_range": list(params["ngram_range"])},
        "classes": list(pipe.classes_), "input": "ml.text.normalise(text) (olid=False at inference)",
        "sklearn": sklearn.__version__, "python": sys.version.split()[0],
        "created": time.strftime("%Y-%m-%d"), **meta}, indent=2), encoding="utf-8")


def offensive_tasks(results):
    OFF = ["NOT_OFFENSIVE", "OFFENSIVE"]
    tamil_all = pd.read_csv(PROCESSED / "tamil_offensive.csv", keep_default_na=False)
    olid = pd.read_csv(PROCESSED / "olid_offensive.csv", keep_default_na=False)
    tamil = tamil_all[tamil_all["label"] != ""]  # not-Tamil excluded
    T = {s: tamil[tamil["split"] == s] for s in ("train", "dev", "test")}
    E = {s: olid[olid["split"] == s] for s in ("train", "dev", "test")}

    # Leakage-sensitivity subsets: test rows whose text also occurs in that task's train split.
    def overlap(test, train):
        return test["text_norm"].map(dup_key).isin(set(train["text_norm"].map(dup_key)))

    final = {}
    for name, D, train_note in [("tamil_offensive", T, "official train"),
                                ("english_offensive", E, "OLID train minus carved dev")]:
        t0 = time.time()
        params, rows = grid_search(CHAR_GRID, [D["train"]], [D["dev"]])
        _, word_rows = grid_search(WORD_GRID, [D["train"]], [D["dev"]])
        pipe = make_pipeline(params).fit(D["train"]["text_norm"], D["train"]["label"])
        pred = pipe.predict(D["test"]["text_norm"])
        ov = overlap(D["test"], D["train"]).to_numpy()
        res = {"params": params, "grid": rows, "word_grid": word_rows, "train_rows": len(D["train"]),
               "train_note": train_note,
               "dev": evaluate(D["dev"]["label"], pipe.predict(D["dev"]["text_norm"]), OFF),
               "test": evaluate(D["test"]["label"], pred, OFF),
               "test_no_train_overlap": evaluate(D["test"]["label"][~ov], pred[~ov], OFF),
               "test_overlap_rows": int(ov.sum()), "seconds": round(time.time() - t0, 1)}
        if name == "tamil_offensive":
            nt = tamil_all[(tamil_all["split"] == "test") & (tamil_all["label"] == "")]
            res["not_tamil_test_predicted_offensive"] = float((pipe.predict(nt["text_norm"]) == "OFFENSIVE").mean())
            res["not_tamil_test_rows"] = len(nt)
        save_model(name, pipe, params, {"train": train_note, "test_macro_f1": res["test"]["macro_f1"]})
        results[name] = res
        final[name] = pipe
        print(f"{name}: {params} dev={res['dev']['macro_f1']:.3f} test={res['test']['macro_f1']:.3f}")

    # Combined Tamil + English model, selected on both dev sets.
    t0 = time.time()
    params, rows = grid_search(CHAR_GRID, [T["train"], E["train"]], [T["dev"], E["dev"]])
    train = pd.concat([T["train"], E["train"]])
    pipe = make_pipeline(params).fit(train["text_norm"], train["label"])
    res = {"params": params, "grid": rows, "train_rows": len(train), "seconds": None}
    for lang, D in [("tamil", T), ("english", E)]:
        pred = pipe.predict(D["test"]["text_norm"])
        res[f"{lang}_dev"] = evaluate(D["dev"]["label"], pipe.predict(D["dev"]["text_norm"]), OFF)
        res[f"{lang}_test"] = evaluate(D["test"]["label"], pred, OFF)
    res["seconds"] = round(time.time() - t0, 1)
    save_model("combined_offensive", pipe, params,
               {"train": "Tamil train + OLID train (minus dev)", "experiment": True})
    results["combined_offensive"] = res
    print(f"combined: {params} tamil={res['tamil_test']['macro_f1']:.3f} english={res['english_test']['macro_f1']:.3f}")


def lovo_splits(df, videos):
    """Yield (held_video, train_df, test_df); duplicate groups in the held video are removed from train."""
    for v in videos:
        test = df[df["video"] == v]
        train = df[(df["video"] != v) & df["video"].isin(videos) & ~df["dup_group"].isin(set(test["dup_group"]))]
        yield v, train, test


def spam_task(results):
    SP = ["NOT_SPAM", "SPAM"]
    df = pd.read_csv(PROCESSED / "youtube_spam.csv", keep_default_na=False)
    videos = sorted(df["video"].unique())

    def inner_select(pool_videos):
        scores = {i: [] for i in range(len(CHAR_GRID))}
        for _, tr, va in lovo_splits(df, pool_videos):
            _, rows = grid_search(CHAR_GRID, [tr], [va])
            for i, r in enumerate(rows):
                scores[i].append(r["dev_macro_f1"])
        means = {i: float(np.mean(s)) for i, s in scores.items()}
        best = max(means, key=means.get)
        return CHAR_GRID[best], means[best]

    t0 = time.time()
    folds, y_true, y_pred = [], [], []
    for v, tr, te in lovo_splits(df, videos):
        params, inner = inner_select([u for u in videos if u != v])
        pred = make_pipeline(params).fit(tr["text_norm"], tr["label"]).predict(te["text_norm"])
        removed = int(((df["video"] != v) & df["dup_group"].isin(set(te["dup_group"]))).sum())
        folds.append({"video": v, "params": params, "inner_cv_macro_f1": inner, "train_rows": len(tr),
                      "train_rows_removed_as_duplicates": removed,
                      "test": evaluate(te["label"], pred, SP)})
        y_true += te["label"].tolist()
        y_pred += pred.tolist()
        print(f"spam held-out {v}: {params} macro-F1={folds[-1]['test']['macro_f1']:.3f}")

    # Deployable model: select with group-safe LOVO over all five videos, then fit on everything.
    params, cv = inner_select(videos)
    pipe = make_pipeline(params).fit(df["text_norm"], df["label"])
    save_model("spam", pipe, params, {"train": "all 5 videos", "lovo_cv_macro_f1": cv})
    results["spam"] = {"folds": folds, "pooled": evaluate(y_true, y_pred, SP), "final_params": params,
                       "final_cv_macro_f1": cv, "rows": len(df), "seconds": round(time.time() - t0, 1)}


# ---------------------------------------------------------------- report

def fmt_params(p):
    return f"`{p['analyzer']}` {tuple(p['ngram_range'])}, C={p['C']}"


def class_table(ev):
    lines = ["| Class | Precision | Recall | F1 | Support |", "|---|---|---|---|---|"]
    for l in ev["labels"]:
        c = ev["per_class"][l]
        lines.append(f"| {l} | {c['precision']:.3f} | {c['recall']:.3f} | {c['f1-score']:.3f} | {int(c['support'])} |")
    return "\n".join(lines)


def cm_table(ev):
    a, b = ev["labels"]
    m = ev["confusion"]
    return "\n".join([f"| true \\ predicted | {a} | {b} |", "|---|---|---|",
                      f"| **{a}** | {m[0][0]} | {m[0][1]} |", f"| **{b}** | {m[1][0]} | {m[1][1]} |"])


def block(title, ev):
    return (f"**{title}**: macro-F1 **{ev['macro_f1']:.3f}**, accuracy {ev['accuracy']:.3f}, n={ev['n']}\n\n"
            f"{class_table(ev)}\n\n{cm_table(ev)}\n")


def grid_table(rows, extra=None):
    lines = ["| analyzer | n-grams | C | dev macro-F1 |", "|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: -r["dev_macro_f1"])[: extra or len(rows)]:
        lines.append(f"| {r['analyzer']} | {tuple(r['ngram_range'])} | {r['C']} | {r['dev_macro_f1']:.3f} |")
    return "\n".join(lines)


def write_report(R):
    ta, en, co, sp = R["tamil_offensive"], R["english_offensive"], R["combined_offensive"], R["spam"]
    best_word = lambda r: max(x["dev_macro_f1"] for x in r["word_grid"])
    best_char = lambda r: max(x["dev_macro_f1"] for x in r["grid"])
    out = [
        "# ModGuard — ML Results",
        "",
        f"Generated by `scripts/train_eval.py` on {time.strftime('%Y-%m-%d')} "
        f"(scikit-learn {sklearn.__version__}, Python {sys.version.split()[0]}, seed {SEED}).",
        "",
        "<!-- NOTES -->",
        "",
        "## 1. Setup",
        "",
        "- Model: `TfidfVectorizer` (character n-grams, `sublinear_tf`, `min_df=2`) + "
        "`LogisticRegression(class_weight=\"balanced\", solver=\"liblinear\")`.",
        "- Input text: `backend/ml/text.py::normalise()` (HTML unescape, links → `<url>`, "
        "@mentions → `@user`, OLID's `URL` placeholder → `<url>`, repeated placeholders collapsed).",
        "- Grid (chosen on dev only): analyzer ∈ {char_wb, char}, n-grams ∈ {(1,3), (2,5)}, "
        "C ∈ {0.3, 1, 3, 10}.",
        "- Test sets were predicted once, by the final model. No test result was used for any choice.",
        "- Labels: DATASET_REPORT §4. `not-Tamil` rows are excluded from Tamil training and evaluation.",
        "",
        "## 2. Summary (official test sets)",
        "",
        "| Task | Model | Chosen params | Dev macro-F1 | **Test macro-F1** |",
        "|---|---|---|---|---|",
        f"| Tamil/Tanglish offensive | separate | {fmt_params(ta['params'])} | {ta['dev']['macro_f1']:.3f} | **{ta['test']['macro_f1']:.3f}** |",
        f"| Tamil/Tanglish offensive | combined | {fmt_params(co['params'])} | {co['tamil_dev']['macro_f1']:.3f} | **{co['tamil_test']['macro_f1']:.3f}** |",
        f"| English offensive (OLID A) | separate | {fmt_params(en['params'])} | {en['dev']['macro_f1']:.3f} | **{en['test']['macro_f1']:.3f}** |",
        f"| English offensive (OLID A) | combined | {fmt_params(co['params'])} | {co['english_dev']['macro_f1']:.3f} | **{co['english_test']['macro_f1']:.3f}** |",
        f"| YouTube spam | separate | per fold (see §5) | inner LOVO | **{sp['pooled']['macro_f1']:.3f}** (pooled LOVO) |",
        "",
        "## 3. Tamil/Tanglish offensive",
        "",
        f"Train {ta['train_rows']} rows (official train), dev {ta['dev']['n']}, test {ta['test']['n']}. "
        f"Chosen: {fmt_params(ta['params'])}.",
        "",
        block("Test (official)", ta["test"]),
        f"Leakage check: {ta['test_overlap_rows']} test rows have text that also appears in train. "
        f"Without them: macro-F1 {ta['test_no_train_overlap']['macro_f1']:.3f} (n={ta['test_no_train_overlap']['n']}).",
        "",
        f"`not-Tamil` test rows (excluded, n={ta['not_tamil_test_rows']}): the model predicts OFFENSIVE for "
        f"{ta['not_tamil_test_predicted_offensive']:.1%} of them. This only describes how the model behaves; "
        "those rows have no offensive label to score against.",
        "",
        "Dev grid (top 5):",
        "",
        grid_table(ta["grid"], 5),
        "",
        "## 4. English offensive (OLID Level A)",
        "",
        f"Train {en['train_rows']} rows (OLID train minus a 10% stratified dev split, duplicate texts kept together), "
        f"dev {en['dev']['n']}, test {en['test']['n']} (official). Chosen: {fmt_params(en['params'])}.",
        "",
        block("Test (official)", en["test"]),
        f"Leakage check: {en['test_overlap_rows']} test rows also appear in train. Without them: macro-F1 "
        f"{en['test_no_train_overlap']['macro_f1']:.3f} (n={en['test_no_train_overlap']['n']}).",
        "",
        "Dev grid (top 5):",
        "",
        grid_table(en["grid"], 5),
        "",
        "## 5. YouTube spam (leave-one-video-out)",
        "",
        f"{sp['rows']} comments, 5 videos. For each held-out video, the parameters were chosen by inner "
        "leave-one-video-out on the other four. Every comment whose duplicate group (identical text after "
        "normalisation) appears in the held-out video was removed from that fold's training data.",
        "",
        "| Held-out video | Chosen params | Train rows | Removed (dup groups) | Test n | Macro-F1 |",
        "|---|---|---|---|---|---|",
        *[f"| {f['video']} | {fmt_params(f['params'])} | {f['train_rows']} | {f['train_rows_removed_as_duplicates']} | "
          f"{f['test']['n']} | {f['test']['macro_f1']:.3f} |" for f in sp["folds"]],
        f"| **mean** | | | | | **{np.mean([f['test']['macro_f1'] for f in sp['folds']]):.3f}** |",
        "",
        block("Pooled predictions over all 5 held-out videos", sp["pooled"]),
        f"Saved model: fitted on all 5 videos with {fmt_params(sp['final_params'])} "
        f"(group-safe LOVO CV macro-F1 {sp['final_cv_macro_f1']:.3f}).",
        "",
        "## 6. Experiment: one combined Tamil+English offensive model",
        "",
        f"Trained on Tamil train + OLID train ({co['train_rows']} rows). Parameters chosen by the mean of "
        f"the two dev macro-F1 scores: {fmt_params(co['params'])}.",
        "",
        "| Test set | Separate model | Combined model | Δ |",
        "|---|---|---|---|",
        f"| Tamil/Tanglish | {ta['test']['macro_f1']:.3f} | {co['tamil_test']['macro_f1']:.3f} | "
        f"{co['tamil_test']['macro_f1'] - ta['test']['macro_f1']:+.3f} |",
        f"| English (OLID) | {en['test']['macro_f1']:.3f} | {co['english_test']['macro_f1']:.3f} | "
        f"{co['english_test']['macro_f1'] - en['test']['macro_f1']:+.3f} |",
        "",
        block("Combined model on Tamil/Tanglish test", co["tamil_test"]),
        block("Combined model on English test", co["english_test"]),
        "## 7. Char vs word n-grams (dev only, DEBT #3)",
        "",
        "| Task | Best char dev macro-F1 | Best word (1,2) dev macro-F1 |",
        "|---|---|---|",
        f"| Tamil/Tanglish | {best_char(ta):.3f} | {best_word(ta):.3f} |",
        f"| English | {best_char(en):.3f} | {best_word(en):.3f} |",
        "",
        "## 8. Artefacts",
        "",
        "- Models: `backend/ml/models/{tamil_offensive,english_offensive,combined_offensive,spam}.joblib` "
        "plus a `.json` with params and versions (gitignored).",
        "- Full numbers: `data/processed/ml_results.json` (gitignored).",
        "- Reproduce: `py -X utf8 scripts/check_data_quality.py && py -X utf8 scripts/prepare_data.py && "
        "py -X utf8 scripts/train_eval.py`.",
        "",
    ]
    (ROOT / "ML_RESULTS.md").write_text("\n".join(out), encoding="utf-8")


def main():
    results = {}
    offensive_tasks(results)
    spam_task(results)
    (PROCESSED / "ml_results.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    write_report(results)
    print("Written ML_RESULTS.md")


if __name__ == "__main__":
    main()
