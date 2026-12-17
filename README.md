# MODGUARD

**AI-powered community protection and intelligence for Instagram and YouTube creators.**

MODGUARD analyses comments, separates harassment, threats and spam from genuine criticism, explains every recommendation, finds repeated-harassment patterns and keeps an audit trail of moderation decisions. The AI only **recommends**: every moderation action needs the creator's confirmation.

---

## Quick start

Prerequisites: Python 3.11+ and Node.js 18+.

```bash
./start.sh
```

Or run each part yourself:

```bash
# Backend: http://localhost:8000 (API docs at /docs)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then set SECRET_KEY (see below)
uvicorn app.main:app --reload --port 8000
```

```bash
# Frontend: http://localhost:5173
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. You can:
* **Create an account** with email and password, or
* click **Try demo**. This opens a separate demo account preloaded with *synthetic* sample comments.

Generate a `SECRET_KEY`:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Run the tests
```bash
cd backend && .venv/bin/python -m pytest -q
```

---

## What works without any API keys

| Feature | Without credentials |
|---|---|
| Email/password auth, forgot/reset password | ✅ (in development the reset link is shown on screen because no email service is configured) |
| Demo account + synthetic sample comments | ✅ |
| Dataset upload (CSV/JSON/JSONL), column mapping, import, dedupe | ✅ |
| Comment analysis | ✅ with the built-in **demo rule-based analyzer** |
| Moderation Centre, History, Intelligence, Health, Preferences | ✅ (actions on demo and dataset comments change status **inside MODGUARD only**) |
| Instagram / YouTube login, live fetching and moderation | ⚙️ Code is in place. It needs developer credentials (below) and has **not been tested against the real APIs yet** |
| Gemini analysis | ⚙️ Needs `GEMINI_API_KEY` |
| n8n workflow | ⚙️ Needs n8n running and `N8N_WEBHOOK_URL` set |

---

## Architecture

```
React (Vite, Tailwind, Recharts) ──/api──► FastAPI
                                             ├── Auth (bcrypt + JWT), validation, per-user data isolation
                                             ├── Ingestion: sample data │ CSV/JSON datasets │ Instagram API │ YouTube Data API v3
                                             ├── SQLite (SQLAlchemy 2, PostgreSQL-compatible schema)
                                             ├── Analysis pipeline:  n8n webhook → Gemini API → demo analyzer (automatic fallback)
                                             │      └── creator-preference policy layer (applied to every engine's output)
                                             ├── Intelligence (pattern analysis) & analytics
                                             └── Moderation executor → official platform APIs (after creator confirmation)
```

```
backend/
  app/main.py              FastAPI app, CORS, security headers
  app/config.py            env-based settings
  app/models.py            users, connected_accounts, posts, comments, preferences, datasets, moderation_actions…
  app/security.py          bcrypt, JWT, Fernet encryption of OAuth tokens
  app/routers/             auth, oauth, accounts, comments (+moderation), insights, datasets
  app/services/analyzer.py unified pipeline (n8n / Gemini / demo) + preference policy
  app/services/heuristic.py transparent rule-based demo analyzer (EN / Tamil / Tanglish lexicons)
  app/services/patterns.py repeated-harassment / coordination / suspicious-behaviour analysis
  app/services/platforms.py Instagram + YouTube official API clients
  app/services/ingest.py   CSV/JSON parsing, column auto-mapping, dedupe
  tests/                   pytest suite
frontend/src/pages/        11 app pages + reset password + OAuth completion
n8n/modguard_workflow.json importable n8n workflow
sample_data/               the same synthetic comments as CSV and JSON, for testing dataset upload
```

### Dataset mode vs Live Account mode
The switch in the top bar sets which data every page shows:
* **Dataset mode** shows `sample` and `dataset` sources.
* **Live mode** shows comments fetched from connected Instagram and YouTube accounts.

Both modes use the same analysis pipeline. Sample data is always labelled as synthetic.

### Analysis output (per comment)
```json
{ "comment_id": "…", "comment_text": "…", "sentiment": "negative", "category": "harassment",
  "severity": "high", "confidence": 0.8, "explanation": "Personal attack: …",
  "recommended_action": "review", "requires_human_review": true }
```

**Categories:** `safe`, `criticism`, `negative_opinion`, `sarcasm`, `joke`, `spam`, `profanity`, `harassment`, `hate_speech`, `threat`, `sexual`, `blocked_term`.

**Rules that apply to every engine:**
* Being negative does not make a comment harassment.
* Threats always require human review.
* Low-confidence results are sent for review.

---

## Environment variables
All secrets live in `backend/.env`. The frontend never receives API keys or OAuth tokens. See `backend/.env.example` for the full list.

---

## Gemini setup
1. Create an API key at https://aistudio.google.com/app/apikey.
2. In `backend/.env`, set `GEMINI_API_KEY=...`. Optionally set `GEMINI_MODEL` (default `gemini-3.5-flash-lite`).
3. Restart the backend. **Settings → Integrations** should now show *Gemini API* as active.

Comments are sent in batches of `ANALYSIS_BATCH_SIZE`, with a JSON response schema. If a request fails, that batch falls back to the demo analyzer, and the UI shows a warning.

---

## n8n setup (optional)
1. Run n8n, for example with `npx n8n` or Docker: `docker run -it --rm -p 5678:5678 n8nio/n8n`.
2. In n8n, choose **Import from file** and select `n8n/modguard_workflow.json`.
3. Create a **Header Auth** credential:
   * Name: `x-goog-api-key`
   * Value: your Gemini key
   
   Select this credential in the *Gemini Analysis* node.
4. Optional: in the **Settings** node, set `sharedSecret`, and put the same value in `N8N_WEBHOOK_SECRET`.
5. Activate the workflow.
6. In `backend/.env`, set `N8N_WEBHOOK_URL=http://localhost:5678/webhook/modguard-analyze`.

The flow is: Webhook → Settings → Receive Comment Batch → Validate Input → Build Analysis Prompt → Gemini Analysis (sentiment, harassment, spam and context as ordered steps in one structured call) → Risk Assessment → Generate Moderation Recommendation → Return Structured JSON.

The backend contract has been tested with a mock webhook. **The workflow itself has not yet been run inside a real n8n instance.** If n8n is unreachable, MODGUARD falls back to Gemini, then to the demo analyzer.

---

## Instagram (Meta) setup: "Instagram API with Instagram Login"
Supported accounts: **Instagram Professional accounts (Business or Creator)** only. Personal accounts cannot use this API.

1. At https://developers.facebook.com, create an app (type **Business**). Add the **Instagram** product, then choose **API setup with Instagram login**.
2. Copy the **Instagram App ID** and **Instagram App Secret** from that page. These are *not* the Facebook App ID. Set them in `backend/.env`:
   * `INSTAGRAM_APP_ID`
   * `INSTAGRAM_APP_SECRET`
3. Under **Business login settings → OAuth redirect URIs**, add exactly the value of `INSTAGRAM_REDIRECT_URI`.
   * Meta may require **HTTPS**. For local testing, expose the backend with a tunnel such as `cloudflared tunnel --url http://localhost:8000` or `ngrok http 8000`.
   * Then set `INSTAGRAM_REDIRECT_URI=https://<tunnel>/api/oauth/instagram/callback`, and set `BACKEND_URL` to match.
4. Permissions requested:
   * `instagram_business_basic`
   * `instagram_business_manage_comments`
5. While the app is in development mode:
   * Go to **App roles → Roles → Instagram testers** and add the Instagram account.
   * Accept the invite in Instagram (Settings → Apps and websites → Tester invites).
   * Public use requires Meta **App Review** for these permissions.
6. Token handling:
   * The 1-hour token is exchanged for a 60-day long-lived token.
   * MODGUARD refreshes it automatically when it is within 7 days of expiry.
   * The token is stored Fernet-encrypted and never sent to the browser.

**Capabilities:**
* Read media and comments on *your own* posts.
* Hide or unhide comments (reversible).
* Delete comments (**permanent**).
* The API cannot read comments on other people's posts. A pasted URL only works if it is one of your own posts.

---

## Google / YouTube setup
1. At https://console.cloud.google.com, create a project and enable **YouTube Data API v3**.
2. **OAuth consent screen**:
   * Choose External and leave it in Testing.
   * Add your Google account as a **test user**.
   * Add the scopes `openid`, `email`, `profile` and `https://www.googleapis.com/auth/youtube.force-ssl`. `youtube.force-ssl` is a *sensitive* scope, so production use needs Google verification.
3. **Credentials → Create credentials → OAuth client ID → Web application**:
   * Authorized redirect URI: `http://localhost:8000/api/oauth/youtube/callback` (the value of `GOOGLE_REDIRECT_URI`).
4. Copy the Client ID and Secret into `backend/.env`:
   * `GOOGLE_CLIENT_ID`
   * `GOOGLE_CLIENT_SECRET`
5. The flow uses PKCE and `access_type=offline` to get a refresh token. Tokens are encrypted at rest, refreshed automatically and revoked when you disconnect.

**Capabilities:**
* List your channel's uploads and read comment threads (1 quota unit per page).
* `comments.setModerationStatus`: **Hold for review** or **Reject** (50 units per call).
* Rejected comments *may* be restorable from YouTube Studio. This is not guaranteed.
* The default quota is 10,000 units/day.
* MODGUARD only moderates videos that belong to the connected channel.

---

## Security
* Passwords are hashed with bcrypt. Sessions use JWT bearer tokens (HS256, 12-hour expiry, stored in `localStorage`). For production, consider httpOnly cookies and CSRF protection.
* OAuth uses a `state` parameter, a 15-minute state expiry and PKCE (Google). Login hand-off uses a one-time code, so no JWT ever appears in a URL.
* Platform tokens are encrypted with Fernet and never serialised to clients. Platform passwords are never collected.
* All data queries are scoped to the authenticated user. Tests check that other users cannot see or moderate your comments.
* Uploads are checked for:
  * file extension and a 10 MB size limit
  * binary content
  * UTF-8 encoding
  * JSON/CSV structure
  
  Stored filenames are randomised.
* CORS is restricted to `CORS_ORIGINS`, and basic security headers are set.
* Moderation requests are rejected unless `confirm=true`, and the UI always shows a confirmation dialog first.

---

## Limitations and honesty notes
* **Accuracy has been measured, but only on previously inspected datasets.** The local ML models were scored on the official DravidianCodeMix Tamil/Tanglish and OLID test splits and on YouTube Spam (leave-one-video-out): see [ML_RESULTS.md](ML_RESULTS.md). The full hybrid pipeline (rules → ML → Gemini → human review) was compared with Gemini alone on a frozen 300-comment set drawn from the same datasets: see [EVAL_RESULTS.md](EVAL_RESULTS.md).
* **This is not an independent evaluation.** All of these datasets were already used in this project for training, tuning or earlier scoring (EVAL_RESULTS.md §1), so the numbers may be optimistic and do not show performance on today's creator comment sections. Samples are small and confidence intervals are wide. An untouched held-out set is still needed.
* **The rule-based demo analyzer on its own** (used when no ML models or API keys are available) has still not been measured on a labelled dataset. It is transparent (it lists its signals) and handles the required examples. Once your team's labelled dataset is available, import it and compare `dataset_label` with `category`.
* **Tamil and Tanglish support** combines a small hand-built lexicon, the local ML model and Gemini. It has been measured only on the previously inspected DravidianCodeMix data (see above), where the hybrid missed about half of the offensive Tamil/Tanglish comments; see [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md).
* **Instagram and YouTube OAuth, fetching and moderation** are implemented against the official API documentation but **untested with real credentials**. Expect small fixes during first real use, such as API version or field changes.
* **Pattern detection** uses heuristics: near-duplicate text, time windows and repeat counts. It reports *evidence levels*, never intent.
* There is no email service, so the password-reset link is only shown on screen in development mode.
* Dataset analysis runs as an in-process background task. For very large datasets, use a job queue such as Celery or RQ.
* **Evaluation:** the hybrid vs Gemini-alone results are in [EVAL_RESULTS.md](EVAL_RESULTS.md) (generated by `scripts/eval_run.py`). A hand-written analysis of the hybrid's false-safe offensive comments is in [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md).
* **Verifying the evaluation freeze on another machine.** `scripts/eval_run.py --run` refuses to start unless every frozen input matches the SHA-256 fingerprints in `data/processed/eval_freeze.json`. Tracked frozen files keep their exact line endings on every platform through `.gitattributes`. Nine frozen files are gitignored and are not in the repository: `backend/ml/models/combined_offensive.joblib`, `backend/ml/models/spam.joblib`, `data/processed/eval_set.csv` and `data/processed/eval_spam_lovo/` (`Eminem`, `KatyPerry`, `LMFAO`, `Psy` and `Shakira` `.joblib`, plus `lovo_manifest.json`). Copy them byte for byte, together with `eval_freeze.json` (also gitignored), for example as a zip archive. Any tool that rewrites line endings (`eval_set.csv` and `lovo_manifest.json` use CRLF) breaks the fingerprints.
