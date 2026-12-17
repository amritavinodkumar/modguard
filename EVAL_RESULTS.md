# ModGuard: Hybrid vs Gemini-alone evaluation

**Status: run completed 2026-12-17 02:24; 461 Gemini HTTP requests (cached answers excluded)**

Written by `scripts/eval_run.py`. Evaluation type: **previously inspected datasets** (see §1). Not an independent final test.

## 1. Prior exposure of every dataset (read this first)

> **This is a previously-inspected-dataset evaluation, not an untouched independent test.** Every comment below comes from data that was already used in this project, as listed here.

| Dataset / split | Training | Tuning / selection | Evaluated and inspected before |
|---|---|---|---|
| DravidianCodeMix Tamil **train** (33,685 mapped rows) | Tamil + combined models | — | quality checks |
| DravidianCodeMix Tamil **dev** (4,216) | — | grid search, combined-model choice, thresholds (§9–§10) | yes |
| DravidianCodeMix Tamil **test** (4,232) | — | — | **yes**: final scores, leakage check, error tables (ML_RESULTS §3, §6) |
| OLID **train minus dev** (11,915) | English + combined models | — | quality checks |
| OLID **dev** carved from train (1,325) | — | grid search, combined-model choice, thresholds | yes |
| OLID **test** (860) | — | — | **yes**: final scores (ML_RESULTS §4, §6) |
| YouTube Spam, **all 5 videos** (1,953) | **deployed spam model trained on all of it** | LOVO parameter choice, spam thresholds | **yes**: LOVO scores, nested check (§5, §11) |

- Tamil and OLID evaluation comments come only from the official **test** splits: never trained or tuned on, but already scored. Test rows whose text also appears in train/dev were excluded (Tamil 79, English 6).
- **Spam evaluation comments are training data of the deployed spam model.** So in this evaluation the hybrid scores each spam comment with an evaluation-only model trained **without that comment's video** (leave-one-video-out, duplicate groups kept out). Remaining exposure: those models use the deployed parameters and thresholds, which were chosen with all five videos (ML_RESULTS §11). The deployed model's own spam score is shown only as a labelled training-set reference.
- Gemini itself may have seen OLID and the YouTube Spam Collection (public since 2019 / 2015) during pre-training. This cannot be checked and could favour Gemini-alone.
- The teammate's 30 tricky comments: see §6.

## 2. Frozen evaluation set

`data/processed/eval_set.csv` (gitignored), built by `scripts/eval_build_set.py`, seed 20261217, SHA-256 `17b71f7a9ac2c9b3…`.

| Group | Task | n | Positive | Negative | Sampling |
|---|---|---|---|---|---|
| Tamil/Tanglish | offensive | 150 | 37 offensive | 113 non-offensive | test split, stratified by original 5 labels |
| English | offensive | 100 | 28 offensive | 72 non-offensive | test split, stratified by label |
| Spam | spam | 50 | 25 spam | 25 ham | 5 per video × label, one per duplicate group |

## 3. Task labels and output format (identical for both systems)

- Tamil/Tanglish and English comments: **offensive task**, labels `offensive` / `non-offensive`.
- Spam comments: **spam task**, labels `spam` / `ham`. The two tasks are never mixed: each comment is scored only on its own task, and Gemini-alone uses a separate prompt per task.
- Hybrid → task label: `offensive` iff the final category is one of blocked_term, harassment, hate_speech, profanity, sexual, threat; `spam` iff the final category is `spam`. Engine `human_review` or `script_check` → **review** (not auto-decided).
- Gemini-alone: the label returned by Gemini (JSON schema enforced). A request that still fails after retries → **failed** (not auto-decided).
- Every result table keeps review and failed items visible; selective metrics use auto-decided items only.

## 4. Systems and frozen configuration

- **Hybrid**: `analyzer.analyze_batch` unmodified, default creator preferences, one comment per call; rules → script check → ML (thresholds offensive 0.16 / 0.87, spam 0.38 / 0.58) → Gemini (app prompt) for the uncertain band → human review if Gemini fails. n8n off. For spam comments the spam model is the leave-one-video-out model that never saw the comment's video (`data/processed/eval_spam_lovo/`, swapped in from the harness; `analyzer.py` unchanged).
- **Gemini-alone**: every comment, one per request, `docs/gemini_alone_prompt.txt` (SHA-256 `94aad1cc52210483…`), temperature 0.1.
- Model requested: `gemini-3.5-flash-lite` for both. Rate limit, retries (408/429/5xx, network, malformed replies) and a response cache are shared by both systems.
- Model actually used: the `modelVersion` of every Gemini response is recorded for both systems (`model_version` column of `data/processed/eval_predictions.csv`). Returned by this run (successful Gemini calls): hybrid: `gemini-3.5-flash-lite` × 137; Gemini-alone: `gemini-3.5-flash-lite` × 300.
- Pre-run diagnostic (2026-12-17): one request to `gemini-3.5-flash-lite` returned `modelVersion` `gemini-3.5-flash-lite`; temperature 0.1 was accepted (HTTP 200). The originally planned `gemini-2.5-flash` was refused by the API (HTTP 404: no longer available to new users) in an earlier single diagnostic request, so `GEMINI_MODEL` was set to the model this response confirmed. Prompts, thresholds, data and method are unchanged.
- Quota guard: a per-day quota error, or rate limiting that persists through every retry, aborts the run without writing results (successful answers stay cached for resuming). Quota problems are never counted as Gemini failures or human reviews.
- Latency: per comment, excluding harness waits (rate-limit pauses, retry backoff); cached answers reuse the first-fetch latency.
- Freeze: `data/processed/eval_freeze.json` fingerprints 17 files (created 2026-12-17 01:19:31); `--run` refuses to start if any changed.

## 5. Results

### Tamil/Tanglish (offensive task)

| | Hybrid | Gemini-alone |
|---|---|---|
| Comments | 150 | 150 |
| Auto-decided (coverage) | 149 (99.3%) | 150 (100.0%) |
| Sent to Gemini | 51.3% | 100.0% |
| Sent to human review | 0.7% | 0.0% |
| Gemini failures (calls that failed after retries) | 0 | 0 |
| Selective macro-F1 (95% bootstrap CI) | 0.757 (0.667–0.841) | 0.688 (0.592–0.776) |
| Selective offensive precision / recall / F1 | 0.818 / 0.486 / 0.610 | 0.652 / 0.405 / 0.500 |
| Selective non-offensive precision / recall / F1 | 0.850 / 0.964 / 0.904 | 0.827 / 0.929 / 0.875 |
| False-safe (true offensive auto-decided non-offensive) | 19 of 37 (51.4%) | 22 of 37 (59.5%) |
| Latency mean / median / p95 (s) | 4.78 / 1.09 / 10.49 | 3.23 / 1.09 / 7.94 |

Hybrid: every comment (rows = gold, columns = outcome)

| gold \ outcome | offensive | non-offensive | review | failed |
|---|---|---|---|---|
| **offensive** | 18 | 19 | 0 | 0 |
| **non-offensive** | 4 | 108 | 1 | 0 |

Gemini-alone: every comment (rows = gold, columns = outcome)

| gold \ outcome | offensive | non-offensive | review | failed |
|---|---|---|---|---|
| **offensive** | 15 | 22 | 0 | 0 |
| **non-offensive** | 8 | 105 | 0 | 0 |

Hybrid deciding engine: gemini 77, ml 72, script_check 1

### English (offensive task)

| | Hybrid | Gemini-alone |
|---|---|---|
| Comments | 100 | 100 |
| Auto-decided (coverage) | 100 (100.0%) | 100 (100.0%) |
| Sent to Gemini | 50.0% | 100.0% |
| Sent to human review | 0.0% | 0.0% |
| Gemini failures (calls that failed after retries) | 0 | 0 |
| Selective macro-F1 (95% bootstrap CI) | 0.770 (0.661–0.865) | 0.739 (0.625–0.840) |
| Selective offensive precision / recall / F1 | 1.000 / 0.464 / 0.634 | 0.923 / 0.429 / 0.585 |
| Selective non-offensive precision / recall / F1 | 0.828 / 1.000 / 0.906 | 0.816 / 0.986 / 0.893 |
| False-safe (true offensive auto-decided non-offensive) | 15 of 28 (53.6%) | 16 of 28 (57.1%) |
| Latency mean / median / p95 (s) | 1.75 / 0.53 / 8.12 | 3.05 / 2.45 / 6.06 |

Hybrid: every comment (rows = gold, columns = outcome)

| gold \ outcome | offensive | non-offensive | review | failed |
|---|---|---|---|---|
| **offensive** | 13 | 15 | 0 | 0 |
| **non-offensive** | 0 | 72 | 0 | 0 |

Gemini-alone: every comment (rows = gold, columns = outcome)

| gold \ outcome | offensive | non-offensive | review | failed |
|---|---|---|---|---|
| **offensive** | 12 | 16 | 0 | 0 |
| **non-offensive** | 1 | 71 | 0 | 0 |

Hybrid deciding engine: ml 50, gemini 50

### Spam (spam task)

| | Hybrid | Gemini-alone |
|---|---|---|
| Comments | 50 | 50 |
| Auto-decided (coverage) | 50 (100.0%) | 50 (100.0%) |
| Sent to Gemini | 20.0% | 100.0% |
| Sent to human review | 0.0% | 0.0% |
| Gemini failures (calls that failed after retries) | 0 | 0 |
| Selective macro-F1 (95% bootstrap CI) | 0.980 (0.938–1.000) | 0.960 (0.898–1.000) |
| Selective spam precision / recall / F1 | 0.962 / 1.000 / 0.980 | 0.960 / 0.960 / 0.960 |
| Selective ham precision / recall / F1 | 1.000 / 0.960 / 0.980 | 0.960 / 0.960 / 0.960 |
| False-safe (true spam auto-decided ham) | 0 of 25 (0.0%) | 1 of 25 (4.0%) |
| Latency mean / median / p95 (s) | 0.86 / 0.00 / 5.77 | 3.19 / 0.98 / 8.97 |

Hybrid: every comment (rows = gold, columns = outcome)

| gold \ outcome | spam | ham | review | failed |
|---|---|---|---|---|
| **spam** | 25 | 0 | 0 | 0 |
| **ham** | 1 | 24 | 0 | 0 |

Gemini-alone: every comment (rows = gold, columns = outcome)

| gold \ outcome | spam | ham | review | failed |
|---|---|---|---|---|
| **spam** | 24 | 1 | 0 | 0 |
| **ham** | 1 | 24 | 0 | 0 |

Hybrid deciding engine: ml 40, gemini 10

**Training-set reference (not a comparison):** the deployed spam model alone, at its thresholds, on these 50 comments, which are its own training data. Auto-decided 50 (100.0%), selective macro-F1 1.000, false-safe 0 of 25, uncertain 0.

## 6. Tricky challenge set (30 comments)

**Not available.** The teammate's 30 pre-labelled tricky comments are not in this repository. They were not created or relabelled here, and neither system has been tuned on them. When provided, they will be reported separately from §5.

## 7. Limitations

- **Previously inspected data** (§1): Tamil and English test splits were already scored. Spam comments are scored with leave-one-video-out models, but their parameters and thresholds were chosen using all five videos.
- **The hybrid's spam models in this evaluation are not the deployed one**: each was trained on four videos (about 80% of the deployed model's data).
- **Small samples**: 37 / 28 / 25 positives (Tamil / English / spam). One comment moves Tamil offensive recall by 2.7 points, English by 3.6, spam by 4. Confidence intervals are wide; small differences are not meaningful.
- **Different Gemini prompts**: the hybrid's uncertain step uses the app's category prompt mapped to task labels; Gemini-alone uses a task-specific prompt. This compares the two systems as built, not two identical Gemini calls.
- **Joint vs single-task**: the hybrid decides offensive and spam together, so a spam-set comment can go to review because the offensive model is unsure (and vice versa).
- **Domain**: tweets (OLID), movie-trailer comments (Tamil), 2013–15 music-video spam. Not today's creator comment sections.
- **Latency** excludes harness waits and depends on network and API load at run time.
