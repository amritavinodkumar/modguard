# ModGuard — DEBT ledger

States: **OPEN** (unresolved question) · **BET** (assumption we're running with, must be checked) · **RECORDED** (known shortcut, accepted for now) · **PAID** (resolved)

| # | State | Item | How we'll settle it |
|---|---|---|---|
| 1 | PAID | DravidianCodeMix labels confirmed (note the dataset's own spelling `Offensive_Untargetede`). Mapping approved in DATASET_REPORT §4 | — |
| 2 | RECORDED | No "threat" label in any training dataset; threats come from rules + Gemini only | Report as a limitation |
| 3 | PAID | Char n-grams beat word n-grams on dev (+0.02 macro-F1, Tamil and English) | ML_RESULTS.md §7 |
| 4 | OPEN | Confidence thresholds for when ML defers to Gemini / human review | Tune on dev data before analyzer integration |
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
