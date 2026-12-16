# ModGuard — SPEC

**AI-assisted comment moderation for YouTube creators**
Build with AI sprint (KCT × BGU), Dec 2026 · Team of 3

---

## 1. Problem

YouTube creators who publish in **Tamil, Tanglish and English** get comment sections full of harassment, threats and spam mixed in with honest criticism. Most moderation tools are English-first, and keyword filters flag jokes and fair criticism as abuse.

## 2. Goal

Help a creator review their comments quickly and fairly:
1. fetch or import comments,
2. classify each one (offensive / threat / spam / criticism / safe …) with a confidence and a one-sentence explanation,
3. recommend an action (keep / review / hold / reject),
4. **never act without the creator's confirmation.**

## 3. Scope

### In scope (current)
- **YouTube** via the official Data API v3: list own uploads, read comment threads, hold for review / reject after creator confirmation.
- **Dataset mode**: upload CSV/JSON comments, or use the synthetic demo account.
- **Analysis pipeline**: n8n webhook → Gemini → built-in rule analyzer (automatic fallback), plus the creator-preference policy layer.
- **ML layer (in progress, branch `ml-layer`)**: TF-IDF char n-gram + Logistic Regression classifiers for Tamil/Tanglish offensive, English offensive and spam. See `DATASET_REPORT.md` and `ML_RESULTS.md`.
- Moderation Centre, History (audit trail), Intelligence (repeated-harassment patterns), Preferences.

### Future work
- **Instagram**. API client code exists but is untested against the real API and is not part of the current milestone.
- Kannada and Malayalam.
- Images, voice, video.

## 4. Pipeline

```
Comments (YouTube API | dataset upload | demo)
  → analyzer: n8n → Gemini → rule analyzer (fallback)   [ML models to be added here]
  → preference policy (blocked terms, sensitivity)
  → recommendation + explanation
  → creator confirms → YouTube moderation API (or local status for dataset/demo)
  → audit log (SQLite)
```

Rules that apply to every engine:
- Negative or critical ≠ harassment.
- Threats always require human review.
- Low-confidence results go to review.

## 5. ML milestone

| Task | Data | Split | Labels |
|---|---|---|---|
| Tamil/Tanglish offensive | DravidianCodeMix-2020 (Tamil) | official train / dev / test | NOT_OFFENSIVE vs OFFENSIVE (4 offensive labels merged; `not-Tamil` excluded) |
| English offensive | OLID Level A | official train / test (dev carved from train) | NOT → NOT_OFFENSIVE, OFF → OFFENSIVE |
| Spam | YouTube Spam Collection (5 videos) | leave-one-video-out, duplicate groups kept together | 0 → NOT_SPAM, 1 → SPAM |

Model: `TfidfVectorizer(analyzer="char_wb")` + `LogisticRegression(class_weight="balanced")`.
Tuning uses dev data only. Official test sets are used once, for final evaluation.
Report macro-F1, per-class P/R/F1 and confusion matrices.

## 6. Tech stack

| Layer | Tool |
|---|---|
| Backend | Python 3.11, FastAPI, SQLAlchemy 2, SQLite |
| Frontend | React (Vite, Tailwind, Recharts) |
| ML | pandas, scikit-learn |
| LLM | Gemini API (structured JSON output) |
| Workflow (optional) | n8n |
| Auth | bcrypt + JWT; OAuth tokens Fernet-encrypted |

## 7. Safety and ethics

- The AI only recommends; the creator makes every moderation decision.
- No real user comments in the repo; demo data is synthetic. Raw datasets and model files are gitignored.
- Secrets only in `backend/.env`.
