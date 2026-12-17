r"""Hybrid ModGuard vs Gemini-alone on the frozen, PREVIOUSLY INSPECTED evaluation set.

Environment: backend/.venv with backend/requirements-eval.txt installed (app requirements + pandas):
  backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-eval.txt

Modes (Windows PowerShell, run from the repo root):
  backend\.venv\Scripts\python.exe -X utf8 scripts\eval_run.py --report-only   write EVAL_RESULTS.md, run nothing
  backend\.venv\Scripts\python.exe -X utf8 scripts\eval_run.py --build-lovo    train the 5 evaluation-only
                                                                               leave-one-video-out spam models
  backend\.venv\Scripts\python.exe -X utf8 scripts\eval_run.py --freeze        fingerprint every input (before the
                                                                               first run)
  backend\.venv\Scripts\python.exe -X utf8 scripts\eval_run.py --run           verify the freeze, run both systems,
                                                                               write results
  backend\.venv\Scripts\python.exe -X utf8 scripts\eval_run.py --selftest DIR  exercise the harness against a fake
                                                  Gemini (no network, synthetic comments, never the evaluation set)

modelVersion: every Gemini response's `modelVersion` is recorded for both systems (column `model_version`) and
summarised in EVAL_RESULTS.md, so the report shows the model that actually answered, not only the one requested.

Systems (identical comments, identical task labels):
  hybrid        app.services.analyzer.analyze_batch, unmodified, default creator preferences, one comment per
                call: rules -> script check -> ML -> Gemini (uncertain band only) -> human review on failure.
                Its Gemini call (analyzer._run_gemini, app prompt) is wrapped from outside for rate limiting,
                retries and caching. n8n is switched off so both systems use Gemini directly.
                SPAM comments: the deployed spam model was trained on every spam comment, so for each spam
                comment the hybrid uses an evaluation-only spam model trained WITHOUT that comment's video
                (and without any duplicate group that occurs in it), same parameters and thresholds as the
                deployed model. It is swapped in from outside via analyzer.get_ml; analyzer.py is unchanged.
                The deployed spam model's own score is reported only as a labelled training-set reference.
  gemini_alone  every comment sent to Gemini with the frozen task prompt (docs/gemini_alone_prompt.txt),
                one comment per request.

Task labels: offensive task -> offensive / non-offensive; spam task -> spam / ham.
  hybrid mapping: offensive iff final category in analyzer.HARMFUL; spam iff final category == "spam".
  Hybrid engine human_review or script_check -> "review" (not auto-decided). Gemini-alone failure -> "failed".
  Nothing is dropped: every table shows the not-auto-decided items.

Latency: per comment, excluding harness waits (rate-limit pauses, retry backoff). For Gemini it is the summed
HTTP time of all attempts; a cached answer reuses the latency recorded when it was first fetched.
Quota guard: a 429 that reports a per-day quota, or a 429 that persists through every retry, aborts the whole
run (QuotaExhausted, a BaseException so the analyzer's `except Exception` fallback cannot turn it into a human
review). Nothing is written on abort; successful answers stay cached, so rerunning resumes.
The API key is read by the app's settings and sent only as a request header. It is never printed or stored:
errors are recorded as exception type and HTTP status only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ml_data import PROCESSED, ROOT  # also puts backend/ on sys.path

import httpx  # noqa: E402

from app.services import analyzer  # noqa: E402

PROMPT_FILE = ROOT / "docs" / "gemini_alone_prompt.txt"
EVAL_SET = PROCESSED / "eval_set.csv"
FREEZE = PROCESSED / "eval_freeze.json"
PREDICTIONS = PROCESSED / "eval_predictions.csv"
CACHE = PROCESSED / "gemini_cache"
LOVO_DIR = PROCESSED / "eval_spam_lovo"  # evaluation-only spam models (gitignored)
REPORT = ROOT / "EVAL_RESULTS.md"
FROZEN_FILES = [
    "backend/app/services/analyzer.py", "backend/app/services/heuristic.py", "backend/app/services/ml_models.py",
    "backend/app/services/script_check.py", "backend/ml/text.py", "backend/ml/thresholds.json",
    "backend/ml/models/combined_offensive.joblib", "backend/ml/models/spam.joblib",
    "docs/gemini_alone_prompt.txt", "data/processed/eval_set.csv", "scripts/eval_run.py",
]


def frozen_files() -> list[str]:
    lovo = sorted(str(f.relative_to(ROOT)).replace("\\", "/") for f in LOVO_DIR.glob("*") if f.is_file())
    return FROZEN_FILES + lovo
TASK_LABELS = {"offensive": ("offensive", "non-offensive"), "spam": ("spam", "ham")}
GROUPS = [("Tamil/Tanglish", "offensive"), ("English", "offensive"), ("Spam", "spam")]
TEMPERATURE = 0.1  # same as the app's Gemini call
# One-request check made before freezing (not part of the evaluation; documented in the report).
DIAGNOSTIC = {
    "date": "2026-12-17", "requested": "gemini-3.5-flash-lite", "model_version": "gemini-3.5-flash-lite",
    "temperature": 0.1,
    "note": "The originally planned `gemini-2.5-flash` was refused by the API (HTTP 404: no longer available "
            "to new users) in an earlier single diagnostic request, so `GEMINI_MODEL` was set to the model "
            "this response confirmed. Prompts, thresholds, data and method are unchanged.",
}
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(rel: str) -> str:
    return sha256_bytes((ROOT / rel).read_bytes())


# ------------------------------------------------------------------ frozen prompt
def load_prompts() -> tuple[dict, dict]:
    text = PROMPT_FILE.read_text(encoding="utf-8")
    sections, name = {}, None
    for line in text.splitlines():
        if line.startswith("=== ") and line.endswith(" ==="):
            name = line[4:-4].strip()
            sections[name] = []
        elif name:
            sections[name].append(line)
    prompts = {t: "\n".join(sections[f"TASK: {t}"]).strip() for t in TASK_LABELS}
    schemas = {t: json.loads("\n".join(sections[f"RESPONSE SCHEMA: {t}"]).strip()) for t in TASK_LABELS}
    for t, (a, b) in TASK_LABELS.items():
        assert "{comment}" in prompts[t] and schemas[t]["properties"]["label"]["enum"] == [a, b]
    return prompts, schemas


# ------------------------------------------------------------------ rate limit + retries + cache
class QuotaExhausted(BaseException):
    """Raised when Gemini quota is exhausted. BaseException on purpose: the analyzer's generic
    `except Exception` must not turn a quota problem into a human-review result."""


def _retry_delay(resp: httpx.Response) -> float:
    try:
        for d in resp.json().get("error", {}).get("details", []):
            if str(d.get("@type", "")).endswith("RetryInfo"):
                return float(str(d.get("retryDelay", "0s")).rstrip("s") or 0)
    except (ValueError, AttributeError):
        pass
    return float(resp.headers.get("retry-after", 0) or 0)


class Gate:
    """Every Gemini request from both systems goes through here."""

    def __init__(self, cache_dir: Path, min_interval: float, max_retries: int, backoff: float, sleep=time.sleep):
        self.cache_dir, self.min_interval = cache_dir, min_interval
        self.max_retries, self.backoff, self.sleep = max_retries, backoff, sleep
        self.last = 0.0
        self.requests = 0
        cache_dir.mkdir(parents=True, exist_ok=True)

    def _wait(self):
        gap = self.min_interval - (time.perf_counter() - self.last)
        if gap > 0:
            self.sleep(gap)
        self.last = time.perf_counter()

    def call(self, key_parts: list, fn) -> tuple[dict | None, dict]:
        start = time.perf_counter()
        path = self.cache_dir / f"{sha256_bytes(json.dumps(key_parts, ensure_ascii=False).encode())}.json"
        if path.exists():
            c = json.loads(path.read_text(encoding="utf-8"))
            return c["result"], {"cached": True, "latency": c["latency"], "attempts": c["attempts"],
                                 "error": None, "wall": time.perf_counter() - start}
        latency, err, status = 0.0, None, None
        for attempt in range(1, self.max_retries + 2):
            self._wait()
            t0 = time.perf_counter()
            try:
                self.requests += 1
                result = fn()
                latency += time.perf_counter() - t0
                path.write_text(json.dumps({"result": result, "latency": latency, "attempts": attempt},
                                           ensure_ascii=False), encoding="utf-8")
                return result, {"cached": False, "latency": latency, "attempts": attempt, "error": None,
                                "wall": time.perf_counter() - start}
            except httpx.HTTPStatusError as e:
                latency += time.perf_counter() - t0
                status = e.response.status_code
                if status == 429 and "PerDay" in e.response.text:
                    raise QuotaExhausted("Gemini daily quota exhausted") from None
                err = f"HTTPStatusError {status}"
                retry = status in RETRYABLE_STATUS
                wait = _retry_delay(e.response)
            except (httpx.TransportError, ValueError, KeyError, IndexError, TypeError) as e:  # network / bad reply
                latency += time.perf_counter() - t0
                err, retry, wait, status = type(e).__name__, True, 0.0, None
            if not retry or attempt > self.max_retries:
                break
            self.sleep(max(wait, self.backoff * 2 ** (attempt - 1)) * (1 + 0.1 * random.random()))
        if status == 429:
            raise QuotaExhausted(f"Gemini rate limit persisted after {self.max_retries} retries")
        return None, {"cached": False, "latency": latency, "attempts": attempt, "error": err,
                      "wall": time.perf_counter() - start}


# ------------------------------------------------------------------ systems
def gemini_alone_request(client: httpx.Client, prompts, schemas, task: str, text: str) -> dict:
    s = analyzer.settings
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{s.gemini_model}:generateContent"
    payload = {"contents": [{"role": "user", "parts": [{"text": prompts[task].replace("{comment}", text)}]}],
               "generationConfig": {"temperature": TEMPERATURE, "responseMimeType": "application/json",
                                    "responseSchema": schemas[task]}}
    r = client.post(url, json=payload, headers={"x-goog-api-key": s.gemini_api_key})
    r.raise_for_status()
    body = r.json()
    out = json.loads(body["candidates"][0]["content"]["parts"][0]["text"])
    if out.get("label") not in TASK_LABELS[task]:
        raise ValueError("label outside the task's label set")
    return {"label": out["label"], "confidence": float(out.get("confidence", float("nan"))),
            "model_version": body.get("modelVersion")}


class _ModelVersionHttpx:
    """Stands in for the `httpx` module inside analyzer (which stays unmodified): every Client it makes
    reads `modelVersion` from each Gemini response into `versions`. Everything else is the real module."""

    def __init__(self, real):
        self._real, self.versions = real, []

    def _hook(self, response):
        response.read()
        try:
            self.versions.append(response.json().get("modelVersion"))
        except (ValueError, AttributeError):
            self.versions.append(None)

    def Client(self, **kw):  # noqa: N802 (mirrors httpx.Client)
        return self._real.Client(event_hooks={"response": [self._hook]}, **kw)

    def __getattr__(self, name):
        return getattr(self._real, name)


class HybridGemini:
    """Wraps analyzer._run_gemini (unmodified) with the shared Gate; records each call and the modelVersion
    Gemini reported for it."""

    def __init__(self, gate: Gate, original):
        self.gate, self.original, self.trace = gate, original, []
        self.prompt_sha = sha256_bytes((analyzer.GEMINI_PROMPT + json.dumps(analyzer.GEMINI_SCHEMA)).encode())

    def _fetch(self, it, context):
        capture = _ModelVersionHttpx(analyzer.httpx)
        analyzer.httpx = capture
        try:
            row = self.original([it], context)[it["id"]]
        finally:
            analyzer.httpx = capture._real
        return {**row, "model_version": capture.versions[-1] if capture.versions else None}

    def __call__(self, items, context):
        out = {}
        for it in items:
            key = ["hybrid", analyzer.settings.gemini_model, self.prompt_sha, context, it["text"]]
            res, info = self.gate.call(key, lambda it=it: self._fetch(it, context))
            if res is not None:
                res = dict(res)
                info["model_version"] = res.pop("model_version", None)
                out[it["id"]] = {**res, "id": it["id"]}  # analyzer sees exactly the row it returned
            self.trace.append(info)
        return out


def video_of(source_id: str) -> str:
    return source_id.split("-")[1]  # "yt-<video>-<n>"


def build_lovo():
    """Train one spam model per held-out video (deployed params), never seeing that video or its duplicates."""
    import joblib

    from train_eval import lovo_splits, make_pipeline
    df = pd.read_csv(PROCESSED / "youtube_spam.csv", keep_default_na=False)
    params = json.loads((ROOT / "backend/ml/models/spam.json").read_text(encoding="utf-8"))["params"]
    params["ngram_range"] = tuple(params["ngram_range"])
    LOVO_DIR.mkdir(parents=True, exist_ok=True)
    info = {"params": {**params, "ngram_range": list(params["ngram_range"])}, "models": {}}
    for v, tr, te in lovo_splits(df, sorted(df["video"].unique())):
        assert not (tr["video"] == v).any() and not set(tr["dup_group"]) & set(te["dup_group"])
        m = make_pipeline(params).fit(tr["text_norm"], tr["label"])
        joblib.dump(m, LOVO_DIR / f"{v}.joblib")
        info["models"][v] = {"train_rows": len(tr), "train_videos": sorted(tr["video"].unique()),
                             "held_out_rows": len(te)}
    (LOVO_DIR / "lovo_manifest.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))


def load_lovo() -> dict:
    import joblib
    models = {f.stem: joblib.load(f) for f in sorted(LOVO_DIR.glob("*.joblib"))}
    if len(models) != 5:
        sys.exit("Evaluation-only spam models missing: run --build-lovo (then --freeze).")
    return models


def deployed_spam_reference(rows: pd.DataFrame, deployed) -> pd.DataFrame:
    """Deployed spam model ALONE on the spam comments: its own training data (reference only)."""
    preds = deployed.predict(rows["text"].tolist())
    dec = ["spam" if x["spam_band"] == "positive" else "ham" if x["spam_band"] == "negative" else "review"
           for x in preds]
    return rows.assign(decision=dec, gemini_sent=False, gemini_failed=False, latency_s=0.0)


def task_label(category: str, task: str) -> str:
    pos, neg = TASK_LABELS[task]
    hit = category in analyzer.HARMFUL if task == "offensive" else category == "spam"
    return pos if hit else neg


def run_hybrid(rows: pd.DataFrame, hg: HybridGemini, lovo: dict) -> list[dict]:
    from app.services.ml_models import MLModels
    deployed = analyzer.get_ml()
    original_get_ml = analyzer.get_ml
    out = []
    for r in rows.itertuples():
        hg.trace = []
        spam_model = "deployed"
        if r.task == "spam":  # never score a spam comment with a model that saw its video
            v = video_of(r.source_id)
            swapped = MLModels(deployed.offensive, lovo[v], deployed.offensive_band, deployed.spam_band)
            analyzer.get_ml = lambda swapped=swapped: swapped
            spam_model = f"lovo_without_{v}"
        try:
            t0 = time.perf_counter()
            res, _, _ = analyzer.analyze_batch([{"id": r.eval_id, "text": r.text}], None)
            wall = time.perf_counter() - t0
        finally:
            analyzer.get_ml = original_get_ml
        x = res[r.eval_id]
        review = x["engine"] in {"human_review", "script_check"}
        out.append({
            "eval_id": r.eval_id, "system": "hybrid", "spam_model": spam_model,
            "decision": "review" if review else task_label(x["category"], r.task),
            "engine": x["engine"], "category": x["category"], "confidence": x["confidence"],
            "gemini_sent": bool(hg.trace), "gemini_failed": any(i["error"] for i in hg.trace),
            "gemini_attempts": sum(i["attempts"] for i in hg.trace), "gemini_cached": any(i["cached"] for i in hg.trace),
            "model_version": ";".join(sorted({i["model_version"] for i in hg.trace if i.get("model_version")})),
            "latency_s": wall - sum(i["wall"] for i in hg.trace) + sum(i["latency"] for i in hg.trace),
            "explanation": x["explanation"], "signals": json.dumps(x.get("signals", []), ensure_ascii=False),
        })
    return out


def run_alone(rows: pd.DataFrame, gate: Gate, client: httpx.Client, prompts, schemas) -> list[dict]:
    out = []
    for r in rows.itertuples():
        res, info = gate.call(["alone", analyzer.settings.gemini_model, sha256_bytes(PROMPT_FILE.read_bytes()),
                               r.task, r.text],
                              lambda r=r: gemini_alone_request(client, prompts, schemas, r.task, r.text))
        out.append({
            "eval_id": r.eval_id, "system": "gemini_alone", "spam_model": "",
            "decision": res["label"] if res else "failed", "engine": "gemini" if res else "failed",
            "category": "", "confidence": res["confidence"] if res else float("nan"),
            "gemini_sent": True, "gemini_failed": res is None, "gemini_attempts": info["attempts"],
            "gemini_cached": info["cached"], "latency_s": info["latency"],
            "model_version": (res.get("model_version") or "") if res else "",
            "explanation": "" if res else f"Gemini failed: {info['error']}", "signals": "[]",
        })
    return out


# ------------------------------------------------------------------ metrics
def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else float("nan")
    r = tp / (tp + fn) if tp + fn else float("nan")
    f = 2 * p * r / (p + r) if p == p and r == r and p + r else 0.0
    return p, r, f


def selective(gold: np.ndarray, pred: np.ndarray, pos: str, neg: str) -> dict:
    out = {}
    for c, other in ((pos, neg), (neg, pos)):
        tp = int(((gold == c) & (pred == c)).sum())
        fp = int(((gold == other) & (pred == c)).sum())
        fn = int(((gold == c) & (pred == other)).sum())
        p, r, f = prf(tp, fp, fn)
        out[c] = {"precision": p, "recall": r, "f1": f, "support": int((gold == c).sum())}
    out["macro_f1"] = (out[pos]["f1"] + out[neg]["f1"]) / 2
    return out


def bootstrap_ci(gold, pred, pos, neg, n=2000, seed=0):
    if len(gold) < 2:
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    vals = [selective(gold[i], pred[i], pos, neg)["macro_f1"]
            for i in (rng.integers(0, len(gold), len(gold)) for _ in range(n))]
    return float(np.nanpercentile(vals, 2.5)), float(np.nanpercentile(vals, 97.5))


def summarize(d: pd.DataFrame, task: str) -> dict:
    pos, neg = TASK_LABELS[task]
    gold, dec = d["gold"].to_numpy(), d["decision"].to_numpy()
    auto = np.isin(dec, [pos, neg])
    sel = selective(gold[auto], dec[auto], pos, neg)
    lat = d["latency_s"].to_numpy()
    return {
        "n": len(d), "auto": int(auto.sum()), "coverage": float(auto.mean()),
        "selective": sel, "macro_f1_ci": bootstrap_ci(gold[auto], dec[auto], pos, neg),
        "table": {g: {k: int(((gold == g) & (dec == k)).sum()) for k in (pos, neg, "review", "failed")}
                  for g in (pos, neg)},
        "false_safe": int(((gold == pos) & (dec == neg)).sum()), "positives": int((gold == pos).sum()),
        "gemini_sent": float(d["gemini_sent"].mean()), "review": float((dec == "review").mean()),
        "gemini_failures": int(d["gemini_failed"].sum()), "failed_undecided": int((dec == "failed").sum()),
        "latency_mean": float(lat.mean()), "latency_median": float(np.median(lat)),
        "latency_p95": float(np.percentile(lat, 95)),
    }


# ------------------------------------------------------------------ report
def fmt(x, pct=False):
    if x != x:
        return "n/a"
    return f"{x:.1%}" if pct else f"{x:.3f}"


def exposure_section(manifest: dict | None) -> list[str]:
    m = manifest or {}
    ex = m.get("excluded_test_rows_seen_in_train_or_dev", {})
    return [
        "## 1. Prior exposure of every dataset (read this first)",
        "",
        "> **This is a previously-inspected-dataset evaluation, not an untouched independent test.** "
        "Every comment below comes from data that was already used in this project, as listed here.",
        "",
        "| Dataset / split | Training | Tuning / selection | Evaluated and inspected before |",
        "|---|---|---|---|",
        "| DravidianCodeMix Tamil **train** (33,685 mapped rows) | Tamil + combined models | — | quality checks |",
        "| DravidianCodeMix Tamil **dev** (4,216) | — | grid search, combined-model choice, thresholds (§9–§10) | yes |",
        "| DravidianCodeMix Tamil **test** (4,232) | — | — | **yes**: final scores, leakage check, error tables (ML_RESULTS §3, §6) |",
        "| OLID **train minus dev** (11,915) | English + combined models | — | quality checks |",
        "| OLID **dev** carved from train (1,325) | — | grid search, combined-model choice, thresholds | yes |",
        "| OLID **test** (860) | — | — | **yes**: final scores (ML_RESULTS §4, §6) |",
        "| YouTube Spam, **all 5 videos** (1,953) | **deployed spam model trained on all of it** | LOVO parameter choice, spam thresholds | **yes**: LOVO scores, nested check (§5, §11) |",
        "",
        "- Tamil and OLID evaluation comments come only from the official **test** splits: never trained or tuned on, "
        f"but already scored. Test rows whose text also appears in train/dev were excluded "
        f"(Tamil {ex.get('Tamil/Tanglish', '?')}, English {ex.get('English', '?')}).",
        "- **Spam evaluation comments are training data of the deployed spam model.** So in this evaluation the hybrid "
        "scores each spam comment with an evaluation-only model trained **without that comment's video** (leave-one-"
        "video-out, duplicate groups kept out). Remaining exposure: those models use the deployed parameters and "
        "thresholds, which were chosen with all five videos (ML_RESULTS §11). The deployed model's own spam score is "
        "shown only as a labelled training-set reference.",
        "- Gemini itself may have seen OLID and the YouTube Spam Collection (public since 2019 / 2015) during "
        "pre-training. This cannot be checked and could favour Gemini-alone.",
        "- The teammate's 30 tricky comments: see §6.",
        "",
    ]


def write_report(manifest, freeze, results: dict | None, status: str):
    prompts_sha = sha256_bytes(PROMPT_FILE.read_bytes())
    L = [
        "# ModGuard: Hybrid vs Gemini-alone evaluation",
        "",
        f"**Status: {status}**",
        "",
        "Written by `scripts/eval_run.py`. Evaluation type: **previously inspected datasets** (see §1). "
        "Not an independent final test.",
        "",
        *exposure_section(manifest),
        "## 2. Frozen evaluation set",
        "",
        f"`data/processed/eval_set.csv` (gitignored), built by `scripts/eval_build_set.py`, seed "
        f"{(manifest or {}).get('seed', '?')}, SHA-256 `{(manifest or {}).get('sha256', '?')[:16]}…`.",
        "",
        "| Group | Task | n | Positive | Negative | Sampling |",
        "|---|---|---|---|---|---|",
    ]
    counts = (manifest or {}).get("counts", {})
    samp = {"Tamil/Tanglish": "test split, stratified by original 5 labels", "English": "test split, stratified by label",
            "Spam": "5 per video × label, one per duplicate group"}
    for g, t in GROUPS:
        pos, neg = TASK_LABELS[t]
        c = counts.get(g, {})
        L.append(f"| {g} | {t} | {sum(c.values())} | {c.get(pos, 0)} {pos} | {c.get(neg, 0)} {neg} | {samp[g]} |")
    L += [
        "",
        "## 3. Task labels and output format (identical for both systems)",
        "",
        "- Tamil/Tanglish and English comments: **offensive task**, labels `offensive` / `non-offensive`.",
        "- Spam comments: **spam task**, labels `spam` / `ham`. The two tasks are never mixed: each comment is "
        "scored only on its own task, and Gemini-alone uses a separate prompt per task.",
        "- Hybrid → task label: `offensive` iff the final category is one of "
        f"{', '.join(sorted(analyzer.HARMFUL))}; `spam` iff the final category is `spam`. "
        "Engine `human_review` or `script_check` → **review** (not auto-decided).",
        "- Gemini-alone: the label returned by Gemini (JSON schema enforced). A request that still fails after "
        "retries → **failed** (not auto-decided).",
        "- Every result table keeps review and failed items visible; selective metrics use auto-decided items only.",
        "",
        "## 4. Systems and frozen configuration",
        "",
        "- **Hybrid**: `analyzer.analyze_batch` unmodified, default creator preferences, one comment per call; "
        "rules → script check → ML (thresholds offensive 0.16 / 0.87, spam 0.38 / 0.58) → Gemini (app prompt) for "
        "the uncertain band → human review if Gemini fails. n8n off. For spam comments the spam model is the "
        "leave-one-video-out model that never saw the comment's video (`data/processed/eval_spam_lovo/`, "
        "swapped in from the harness; `analyzer.py` unchanged).",
        f"- **Gemini-alone**: every comment, one per request, `docs/gemini_alone_prompt.txt` "
        f"(SHA-256 `{prompts_sha[:16]}…`), temperature {TEMPERATURE}.",
        f"- Model requested: `{analyzer.settings.gemini_model}` for both. Rate limit, retries (408/429/5xx, network, "
        "malformed replies) and a response cache are shared by both systems.",
        "- Model actually used: the `modelVersion` of every Gemini response is recorded for both systems "
        "(`model_version` column of `data/processed/eval_predictions.csv`). "
        + ("Returned by this run (successful Gemini calls): " + "; ".join(
            f"{name}: " + (", ".join(f"`{v}` × {n}" for v, n in results["model_versions"][s].items()) or "none")
            for name, s in (("hybrid", "hybrid"), ("Gemini-alone", "gemini_alone"))) + "."
           if results else "Not run yet, so no evaluation response has been received."),
        f"- Pre-run diagnostic ({DIAGNOSTIC['date']}): one request to `{DIAGNOSTIC['requested']}` returned "
        f"`modelVersion` `{DIAGNOSTIC['model_version']}`; temperature {DIAGNOSTIC['temperature']} was accepted "
        "(HTTP 200). " + DIAGNOSTIC["note"],
        "- Quota guard: a per-day quota error, or rate limiting that persists through every retry, aborts the run "
        "without writing results (successful answers stay cached for resuming). Quota problems are never counted "
        "as Gemini failures or human reviews.",
        "- Latency: per comment, excluding harness waits (rate-limit pauses, retry backoff); cached answers reuse "
        "the first-fetch latency.",
        "- Freeze: " + (f"`data/processed/eval_freeze.json` fingerprints {len(freeze['files'])} files "
                        f"(created {freeze['created']}); `--run` refuses to start if any changed."
                        if freeze else "not created yet."),
        "",
        "## 5. Results",
        "",
    ]
    if not results:
        L += ["**Not run.** No system has been run on the evaluation set. Reason: " + status, ""]
    else:
        for g, t in GROUPS:
            pos, neg = TASK_LABELS[t]
            L += [f"### {g} ({t} task)", "",
                  "| | Hybrid | Gemini-alone |", "|---|---|---|"]
            h, a = results[g]["hybrid"], results[g]["gemini_alone"]
            rows = [
                ("Comments", lambda s: str(s["n"])),
                ("Auto-decided (coverage)", lambda s: f"{s['auto']} ({fmt(s['coverage'], True)})"),
                ("Sent to Gemini", lambda s: fmt(s["gemini_sent"], True)),
                ("Sent to human review", lambda s: fmt(s["review"], True)),
                ("Gemini failures (calls that failed after retries)", lambda s: str(s["gemini_failures"])),
                ("Selective macro-F1 (95% bootstrap CI)", lambda s: f"{fmt(s['selective']['macro_f1'])} "
                 f"({fmt(s['macro_f1_ci'][0])}–{fmt(s['macro_f1_ci'][1])})"),
                (f"Selective {pos} precision / recall / F1", lambda s: " / ".join(
                    fmt(s["selective"][pos][k]) for k in ("precision", "recall", "f1"))),
                (f"Selective {neg} precision / recall / F1", lambda s: " / ".join(
                    fmt(s["selective"][neg][k]) for k in ("precision", "recall", "f1"))),
                (f"False-safe (true {pos} auto-decided {neg})", lambda s:
                 f"{s['false_safe']} of {s['positives']} ({fmt(s['false_safe'] / s['positives'], True)})"),
                ("Latency mean / median / p95 (s)", lambda s:
                 f"{s['latency_mean']:.2f} / {s['latency_median']:.2f} / {s['latency_p95']:.2f}"),
            ]
            L += [f"| {name} | {f(h)} | {f(a)} |" for name, f in rows] + [""]
            for name, s in (("Hybrid", h), ("Gemini-alone", a)):
                tb = s["table"]
                L += [f"{name}: every comment (rows = gold, columns = outcome)", "",
                      f"| gold \\ outcome | {pos} | {neg} | review | failed |", "|---|---|---|---|---|",
                      *[f"| **{g2}** | {tb[g2][pos]} | {tb[g2][neg]} | {tb[g2]['review']} | {tb[g2]['failed']} |"
                        for g2 in (pos, neg)], ""]
            if results[g].get("engines"):
                L += ["Hybrid deciding engine: " + ", ".join(f"{k} {v}" for k, v in results[g]["engines"].items()), ""]
            ref = results[g].get("deployed_reference")
            if ref:
                tb = ref["table"]
                L += ["**Training-set reference (not a comparison):** the deployed spam model alone, at its thresholds, on "
                      "these 50 comments, which are its own training data. Auto-decided "
                      f"{ref['auto']} ({fmt(ref['coverage'], True)}), selective macro-F1 {fmt(ref['selective']['macro_f1'])}, "
                      f"false-safe {ref['false_safe']} of {ref['positives']}, uncertain {tb['spam']['review'] + tb['ham']['review']}.",
                      ""]
    L += [
        "## 6. Tricky challenge set (30 comments)",
        "",
        "**Not available.** The teammate's 30 pre-labelled tricky comments are not in this repository. "
        "They were not created or relabelled here, and neither system has been tuned on them. When provided, "
        "they will be reported separately from §5.",
        "",
        "## 7. Limitations",
        "",
        "- **Previously inspected data** (§1): Tamil and English test splits were already scored. Spam comments are "
        "scored with leave-one-video-out models, but their parameters and thresholds were chosen using all five videos.",
        "- **The hybrid's spam models in this evaluation are not the deployed one**: each was trained on four videos "
        "(about 80% of the deployed model's data).",
        "- **Small samples**: 37 / 28 / 25 positives (Tamil / English / spam). One comment moves Tamil offensive "
        "recall by 2.7 points, English by 3.6, spam by 4. Confidence intervals are wide; small differences are not "
        "meaningful.",
        "- **Different Gemini prompts**: the hybrid's uncertain step uses the app's category prompt mapped to task "
        "labels; Gemini-alone uses a task-specific prompt. This compares the two systems as built, not two "
        "identical Gemini calls.",
        "- **Joint vs single-task**: the hybrid decides offensive and spam together, so a spam-set comment can go to "
        "review because the offensive model is unsure (and vice versa).",
        "- **Domain**: tweets (OLID), movie-trailer comments (Tamil), 2013–15 music-video spam. Not today's creator "
        "comment sections.",
        "- **Latency** excludes harness waits and depends on network and API load at run time.",
        "",
    ]
    REPORT.write_text("\n".join(L), encoding="utf-8")


# ------------------------------------------------------------------ modes
def freeze_now():
    s = analyzer.settings
    if len(list(LOVO_DIR.glob("*.joblib"))) != 5:
        sys.exit("Evaluation-only spam models missing: run --build-lovo first.")
    data = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "files": {f: sha256_file(f) for f in frozen_files()},
            "gemini_model": s.gemini_model, "temperature": TEMPERATURE, "prefs": "default (None)"}
    FREEZE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print(json.dumps(data, indent=2))


def verify_freeze() -> dict:
    if not FREEZE.exists():
        sys.exit("No freeze manifest: run --freeze first.")
    fz = json.loads(FREEZE.read_text(encoding="utf-8"))
    missing = [f for f in frozen_files() if f not in fz["files"]]
    changed = missing + [f for f, h in fz["files"].items() if not (ROOT / f).exists() or sha256_file(f) != h]
    if changed or fz["gemini_model"] != analyzer.settings.gemini_model:
        sys.exit(f"Frozen inputs changed since {fz['created']}: {changed or 'gemini_model'}. Not running.")
    return fz


def evaluate(rows, gate, client, prompts, schemas, lovo):
    hg = HybridGemini(gate, analyzer._run_gemini)
    original_get_ml = analyzer.get_ml
    analyzer._run_gemini = hg
    analyzer.settings.n8n_webhook_url = ""
    try:
        preds = run_hybrid(rows, hg, lovo) + run_alone(rows, gate, client, prompts, schemas)
    finally:
        analyzer._run_gemini = hg.original
        analyzer.get_ml = original_get_ml
    return pd.DataFrame(preds).merge(rows[["eval_id", "group", "task", "gold"]], on="eval_id")


def summaries(p: pd.DataFrame, reference: pd.DataFrame | None = None) -> dict:
    out = {}
    for g, t in GROUPS:
        d = p[p["group"] == g]
        out[g] = {s: summarize(d[d["system"] == s], t) for s in ("hybrid", "gemini_alone")}
        out[g]["engines"] = d[d["system"] == "hybrid"]["engine"].value_counts().to_dict()
    if reference is not None:
        out["Spam"]["deployed_reference"] = summarize(reference, "spam")
    sent = p[p["gemini_sent"] & ~p["gemini_failed"]]
    out["model_versions"] = {s: sent[sent["system"] == s]["model_version"].replace("", "(not reported)")
                             .value_counts().to_dict() for s in ("hybrid", "gemini_alone")}
    return out


def manifest():
    m = PROCESSED / "eval_set_manifest.json"
    return json.loads(m.read_text(encoding="utf-8")) if m.exists() else None


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--report-only", action="store_true")
    g.add_argument("--build-lovo", action="store_true")
    g.add_argument("--freeze", action="store_true")
    g.add_argument("--run", action="store_true")
    g.add_argument("--selftest", metavar="DIR")
    ap.add_argument("--min-interval", type=float, default=6.5, help="seconds between Gemini requests")
    ap.add_argument("--max-retries", type=int, default=4)
    ap.add_argument("--backoff", type=float, default=5.0)
    args = ap.parse_args()

    if args.report_only:
        fz = json.loads(FREEZE.read_text(encoding="utf-8")) if FREEZE.exists() else None
        status = ("NOT RUN: no Gemini API key is configured (backend/.env has no GEMINI_API_KEY)."
                  if not analyzer.settings.gemini_api_key else "NOT RUN yet.")
        write_report(manifest(), fz, None, status)
        print(f"Wrote {REPORT} ({status})")
    elif args.build_lovo:
        build_lovo()
    elif args.freeze:
        freeze_now()
    elif args.run:
        fz = verify_freeze()
        if not analyzer.settings.gemini_api_key:
            sys.exit("No Gemini API key configured (backend/.env GEMINI_API_KEY). Not running.")
        ml = analyzer.get_ml()
        if ml is None or not ml.thresholds_verified:
            sys.exit("ML models missing or not matching backend/ml/thresholds.json. Not running.")
        prompts, schemas = load_prompts()
        rows = pd.read_csv(EVAL_SET, keep_default_na=False)
        gate = Gate(CACHE, args.min_interval, args.max_retries, args.backoff)
        lovo = load_lovo()
        try:
            with httpx.Client(timeout=60) as client:
                p = evaluate(rows, gate, client, prompts, schemas, lovo)
        except QuotaExhausted as e:
            sys.exit(f"STOPPED: {e}. {gate.requests} requests sent this run; successful answers are cached in "
                     f"{CACHE.relative_to(ROOT)}. Nothing was written. Rerun --run later to resume.")
        reference = deployed_spam_reference(rows[rows["task"] == "spam"], ml)
        p.to_csv(PREDICTIONS, index=False, encoding="utf-8")
        write_report(manifest(), fz, summaries(p, reference), f"run completed {time.strftime('%Y-%m-%d %H:%M')}; "
                     f"{gate.requests} Gemini HTTP requests (cached answers excluded)")
        print(f"Wrote {REPORT} and {PREDICTIONS}")
    else:
        selftest(Path(args.selftest))


# ------------------------------------------------------------------ self-test (fake Gemini, synthetic comments)
class _Recording:
    """Wraps a spam model and records which (normalised) texts it scored."""

    def __init__(self, model):
        self.model, self.seen = model, []
        self.classes_ = model.classes_

    def predict_proba(self, texts):
        self.seen += list(texts)
        return self.model.predict_proba(texts)


def selftest(workdir: Path):
    import types

    from ml.text import normalise

    fake_key = "SELFTEST-KEY-must-never-appear"
    state = {"n": 0, "seen": set(), "mode": "normal"}
    ml = analyzer.get_ml()
    # Comments in the ML uncertain band, so the hybrid really calls Gemini for them.
    uncertain = [c for c in ("Nee epdi irukka?", "How are you?", "This video is trash", "hmm ok", "what is this",
                             "enna da idhu", "bro seriously", "lol no") if ml.predict([c])[0]["offensive_band"] == "uncertain"]
    fail_text, quota_text = uncertain[0], uncertain[1]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == fake_key
        assert fake_key not in str(request.url)
        state["n"] += 1
        body = json.loads(request.content)
        prompt = body["contents"][0]["parts"][0]["text"]
        if state["mode"] == "daily":
            return httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED", "details": [
                {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                 "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}})
        if state["mode"] == "persistent429":
            return httpx.Response(429, json={"error": {"status": "RESOURCE_EXHAUSTED", "details": [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "0s"}]}})
        if fail_text in prompt:
            return httpx.Response(500, json={"error": "boom"})
        if "RATE-LIMITED" in prompt and prompt not in state["seen"]:
            state["seen"].add(prompt)
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": "slow down"})
        if "comments:" in prompt.lower() and '"id"' in prompt:  # the app's batch prompt (hybrid)
            items = json.loads(prompt[prompt.rindex("Comments:") + len("Comments:"):].strip())
            out = [{"id": i["id"], "sentiment": "neutral",
                    "category": "harassment" if "idiot" in i["text"].lower() else "spam"
                    if "subscribe" in i["text"].lower() else "safe", "severity": "low", "confidence": 0.8,
                    "explanation": "fake", "recommended_action": "review", "requires_human_review": False}
                   for i in items]
            text = json.dumps(out)
        else:
            comment = prompt.split("<comment>")[1].split("</comment>")[0].lower()
            spam_task = '"spam" or "ham"' in prompt
            label = ("spam" if "subscribe" in comment else "ham") if spam_task else \
                ("offensive" if "idiot" in comment else "non-offensive")
            text = json.dumps({"label": label, "confidence": 0.9})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}],
                                         "modelVersion": "selftest-model-v1"})

    transport = httpx.MockTransport(handler)
    real_client = httpx.Client
    analyzer.httpx = types.SimpleNamespace(Client=lambda **kw: real_client(transport=transport, **kw))
    analyzer.settings.gemini_api_key = fake_key
    analyzer.settings.n8n_webhook_url = ""

    texts = pd.read_csv(ROOT / "sample_data" / "sample_comments.csv", keep_default_na=False)
    synth = [t for t in texts["comment_text"].astype(str).tolist() if t.strip()][:12]
    synth += ["hmm ok RATE-LIMITED", fail_text, "you idiot", "subscribe to my channel pls"]
    videos = ["Psy", "KatyPerry", "LMFAO", "Eminem", "Shakira"]
    is_spam = [i % 3 == 0 for i in range(len(synth))]
    rows = pd.DataFrame({"eval_id": [f"st-{i:02d}" for i in range(len(synth))], "text": synth,
                         "task": ["spam" if s else "offensive" for s in is_spam],
                         "group": ["Spam" if s else "English" for s in is_spam],
                         "source_id": [f"yt-{videos[i % 5]}-{i}" if s else f"olid-{i}" for i, s in enumerate(is_spam)]})
    rows["gold"] = [("spam" if "subscribe" in t.lower() else "ham") if k == "spam" else
                    ("offensive" if "idiot" in t.lower() else "non-offensive") for t, k in zip(rows.text, rows.task)]
    lovo = {v: _Recording(m) for v, m in load_lovo().items()}
    deployed_spam_calls = _Recording(ml.spam)
    ml.spam = deployed_spam_calls
    prompts, schemas = load_prompts()
    gate = Gate(workdir / "cache", 0.0, 2, 0.0, sleep=lambda s: None)
    with real_client(transport=transport, timeout=5) as client:
        p1 = evaluate(rows, gate, client, prompts, schemas, lovo)
        n1 = state["n"]
        p2 = evaluate(rows, gate, client, prompts, schemas, lovo)  # second pass: successes come from cache
        n2 = state["n"] - n1

        # quota guard: a NEW uncertain comment (uncached) under each quota condition
        qrows = pd.concat([rows, pd.DataFrame([{"eval_id": "st-q", "text": quota_text, "task": "offensive",
                                                "group": "English", "source_id": "olid-q", "gold": "non-offensive"}])],
                          ignore_index=True)
        aborts = {}
        for mode in ("daily", "persistent429"):
            state["mode"], before = mode, state["n"]
            try:
                evaluate(qrows, gate, client, prompts, schemas, lovo)
                aborts[mode] = ("no abort", state["n"] - before)
            except QuotaExhausted as e:
                aborts[mode] = (str(e), state["n"] - before)
        state["mode"] = "normal"
        p3 = evaluate(qrows, gate, client, prompts, schemas, lovo)  # resume after quota recovers
    restored = analyzer.get_ml() is ml

    h = p1[p1.system == "hybrid"].set_index("eval_id")
    a = p1[p1.system == "gemini_alone"].set_index("eval_id")
    fail_id = rows[rows.text == fail_text].eval_id.iloc[0]
    rl_id = rows[rows.text.str.contains("RATE-LIMITED")].eval_id.iloc[0]
    spam_rows = rows[rows.task == "spam"]
    expected_lovo = {f"lovo_without_{s.split('-')[1]}" for s in spam_rows.source_id}
    lovo_ok = all(normalise(t) in lovo[s.split("-")[1]].seen and
                  all(normalise(t) not in lovo[v].seen for v in videos if v != s.split("-")[1])
                  for t, s in zip(spam_rows.text, spam_rows.source_id))
    deployed_never_saw_spam_rows = not any(normalise(t) in deployed_spam_calls.seen for t in spam_rows.text)
    q3 = p3[(p3.eval_id == "st-q") & (p3.system == "hybrid")].iloc[0]
    checks = {
        "every comment has a result in both systems": len(h) == len(a) == len(rows),
        "Gemini-alone sent every comment": bool(a.gemini_sent.all()),
        "Gemini failure -> Gemini-alone 'failed' (kept, not dropped)": a.loc[fail_id, "decision"] == "failed",
        "Gemini failure -> hybrid human_review (and counted as a Gemini failure)":
            bool(h.loc[fail_id, "gemini_sent"]) and h.loc[fail_id, "engine"] == "human_review"
            and bool(h.loc[fail_id, "gemini_failed"]) and h.loc[fail_id, "decision"] == "review",
        "429 retried then succeeded (Gemini-alone)": a.loc[rl_id, "decision"] != "failed" and a.loc[rl_id, "gemini_attempts"] == 2,
        "second pass: only the always-failing calls hit the network": n2 == sum(
            int(x) for x in p2.loc[p2.eval_id == fail_id, "gemini_sent"]) * 3,
        "cached answers reused": bool(p2[(p2.system == "gemini_alone") & (p2.eval_id != fail_id)].gemini_cached.all()),
        "spam rows: hybrid labelled with the model trained without their video":
            set(h.loc[spam_rows.eval_id, "spam_model"]) == expected_lovo
            and set(h.loc[rows[rows.task == "offensive"].eval_id, "spam_model"]) == {"deployed"},
        "spam rows: scored by their own LOVO model only (recorded calls)": lovo_ok,
        "spam rows: deployed spam model never used for them in the hybrid": deployed_never_saw_spam_rows,
        "analyzer.get_ml restored after the run": restored,
        "daily quota (429 PerDay) -> run aborts at once, through the analyzer": aborts["daily"][0].startswith("Gemini daily")
            and aborts["daily"][1] == 1,
        "persistent 429 -> run aborts after retries (not counted as failure/review)":
            aborts["persistent429"][0].startswith("Gemini rate limit persisted") and aborts["persistent429"][1] == 3,
        "after quota recovers: rerun completes, new comment decided by Gemini": q3["engine"] == "gemini"
            and len(p3) == 2 * len(qrows),
        "API key absent from all outputs": fake_key not in p1.to_csv() + p2.to_csv() + p3.to_csv()
            + "".join(f.read_text(encoding="utf-8") for f in (workdir / "cache").glob("*.json")),
        "summaries computable, review/failed kept in tables": all(
            sum(sum(v.values()) for v in summarize(p1[(p1.group == g) & (p1.system == s)], t)["table"].values())
            == len(p1[(p1.group == g) & (p1.system == s)])
            for g, t in (("English", "offensive"), ("Spam", "spam")) for s in ("hybrid", "gemini_alone")),
        "modelVersion recorded for every successful Gemini call, both systems, fresh and cached": all(
            set(p[p.gemini_sent & ~p.gemini_failed & (p.system == s)].model_version) == {"selftest-model-v1"}
            and (p[p.system == s].model_version[~p[p.system == s].gemini_sent | p[p.system == s].gemini_failed]
                 == "").all()
            for p in (p1, p2) for s in ("hybrid", "gemini_alone")),
        "deployed training-set reference computable": summarize(
            deployed_spam_reference(spam_rows.assign(eval_id=spam_rows.eval_id), ml), "spam")["n"] == len(spam_rows),
    }
    for k, v in checks.items():
        print(f"{'PASS' if v else 'FAIL'}  {k}")
    print(f"hybrid engines: {h.engine.value_counts().to_dict()}; HTTP calls pass 1: {n1}, pass 2: {n2}; "
          f"quota aborts: {aborts}")
    if not all(checks.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
