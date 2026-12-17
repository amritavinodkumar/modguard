# ModGuard — DEBT ledger

States: **OPEN** (unresolved question) · **BET** (assumption we're running with, must be checked) · **RECORDED** (known shortcut, accepted for now) · **PAID** (resolved)

| # | State | Item | How we'll settle it |
|---|---|---|---|
| 1 | PAID | DravidianCodeMix labels confirmed (note the dataset's own spelling `Offensive_Untargetede`). Mapping approved in DATASET_REPORT §4 | — |
| 2 | RECORDED | No "threat" label in any training dataset; threats come from rules + Gemini only | Report as a limitation |
| 3 | PAID | Char n-grams beat word n-grams on dev (+0.02 macro-F1, Tamil and English) | ML_RESULTS.md §7 |
| 4 | PAID | Thresholds applied 2026-12-16: offensive 0.16 / 0.87 (meets precision ≥ 0.80 and ≤ 10% wrongly cleared for Tamil and English separately on dev; replaces 0.17 / 0.87), spam 0.38 / 0.58 (verified). Margins are thin: Tamil precision 0 spare flags, English 5 spare offensive comments. Stored in tracked `backend/ml/thresholds.json` with model fingerprints | ML_RESULTS.md §9–§11 |
| 5 | BET | Gemini can tell friendly teasing from real harassment in Tanglish | Test on a hand-labelled tricky set |
| 8 | RECORDED | Images, voice and video out of scope | Future work |
| 10 | BET | Repeated-harassment rules in `patterns.py` match what creators expect | Sanity-check with a creator |
| 11 | OPEN | Pass thread context (parent comment) to Gemini? | Default = single comment only |
| 12 | RECORDED | Synthetic demo comments are written by us; may not reflect real comment style | Evaluate ML only on public datasets |
| 13 | RECORDED | n8n workflow only tested against a mock webhook, not a real n8n instance | Backend falls back to Gemini, then rules |
| 14 | BET | Gemini free tier is enough for evaluation | Track call count |
| 15 | PAID | FastAPI vs Streamlit: settled. FastAPI backend + React frontend | — |
| 17 | RECORDED | Instagram support is future work; client code exists but is untested against the real API | Out of current milestone |
| 18 | RECORDED | Training data domains differ from YouTube creator comments (OLID = tweets; spam set = 2015 music videos) | Report as a limitation in ML_RESULTS.md |
| 19 | RECORDED | Analyzer uses the **combined** Tamil+English offensive model. Dev macro-F1 favours separate models (Tamil 0.786 vs 0.780, English 0.733 vs 0.703), but no valid language labels exist to build or test a Tanglish/English router, so routing is future work. The official test results (ML_RESULTS §6) had already been seen when the models were compared | Build a labelled Tanglish/English set; then revisit separate models + router |
| 20 | RECORDED | Script check is not language identification: any Latin-script text (e.g. Hindi or Malay written in Latin letters) counts as supported | Same labelled set as #19 |
| 21 | OPEN | Uncertain band is large: 41% of dev offensive comments (59% of English dev). Short harmless comments often land there, so without Gemini many go to human review | Measure Gemini on the uncertain band; consider better-calibrated or stronger models |
| 22 | PAID | Demo seed no longer hides synthetic spam comments; the demo starts with an empty moderation history | `tests/test_demo.py` |
| 23 | RECORDED | Spam thresholds were chosen and scored on the same out-of-fold predictions; the nested estimate on unseen videos is close (precision 0.942 vs 0.951) but varies by video (Psy 0.82) | ML_RESULTS §11 |
