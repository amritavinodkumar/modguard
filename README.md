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

Open http://localhost:5173, create an account (or sign in with YouTube / Instagram) and connect your channel on **Connected Accounts**.
MODGUARD works only on real comments from your connected accounts; there is no demo account or sample data.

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
| Quick text test (paste comments, see how they are classified) | ✅ with the built-in **rule-based analyzer** |
| YouTube login, comment fetching, live auto-sync and moderation | ⚙️ Needs Google credentials (below). Tested with a real channel |
| Instagram login, fetching and moderation (Unified Login) | ⚙️ Needs Meta credentials and an HTTPS tunnel (below). Tested against a simulated Meta API only; **not yet tested with real credentials** |
| Gemini analysis | ⚙️ Needs `GEMINI_API_KEY` |
| n8n workflow | ⚙️ Needs n8n running and `N8N_WEBHOOK_URL` set |

---

## Architecture

```
React (Vite, Tailwind, Recharts) ──/api──► FastAPI
                                             ├── Auth (bcrypt + JWT), validation, per-user data isolation
                                             ├── Ingestion: Instagram API │ YouTube Data API v3 (manual fetch + auto-sync every 5 min)
                                             ├── SQLite (SQLAlchemy 2, PostgreSQL-compatible schema)
                                             ├── Analysis pipeline:  n8n webhook → Gemini API → rule-based analyzer (automatic fallback)
                                             │      └── creator-preference policy layer (applied to every engine's output)
                                             ├── Intelligence (pattern analysis) & analytics
                                             └── Moderation executor → official platform APIs (after creator confirmation)
```

```
backend/
  app/main.py              FastAPI app, CORS, security headers
  app/config.py            env-based settings
  app/models.py            users, connected_accounts, posts, comments, preferences, moderation_actions…
  app/security.py          bcrypt, JWT, Fernet encryption of OAuth tokens
  app/routers/             auth, oauth, accounts (+ /sync), comments (+moderation), insights
  app/services/analyzer.py analysis pipeline (n8n / Gemini / rules) + preference policy
  app/services/heuristic.py transparent rule-based fallback analyzer (EN / Tamil / Tanglish lexicons)
  app/services/patterns.py repeated-harassment / coordination / suspicious-behaviour analysis
  app/services/platforms.py Instagram + YouTube official API clients
  app/services/ingest.py   comment storage + de-duplication
  app/services/cleanup.py  removes old demo/sample/dataset rows on startup
  tests/                   pytest suite
frontend/src/pages/        10 app pages + reset password + OAuth completion
n8n/modguard_workflow.json importable n8n workflow
```

### Live sync
While MODGUARD is open, it calls `POST /api/accounts/sync` every 5 minutes (and when you click the sync button in the top bar).
For each connected account it checks your 3 newest posts/videos plus the posts you already track (up to 6), stores new comments and analyses them.
On YouTube one sync costs about 10 quota units, well inside the free 10,000 units/day.

Demo mode, the sample comments and dataset upload were removed. On startup the backend deletes any leftover demo account, sample comments and uploaded-dataset rows.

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
2. In `backend/.env`, set `GEMINI_API_KEY=...`. Optionally set `GEMINI_MODEL` (default `gemini-flash-latest`, which always points to the current Flash model).
3. Restart the backend. **Settings → Integrations** should now show *Gemini API* as active.

Comments are sent in batches of `ANALYSIS_BATCH_SIZE`, with a JSON response schema. If a request fails, that batch falls back to the rule-based analyzer, and the UI shows a warning.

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

The backend contract has been tested with a mock webhook. **The workflow itself has not yet been run inside a real n8n instance.** If n8n is unreachable, MODGUARD falls back to Gemini, then to the rule-based analyzer.

---

## Instagram (Meta) setup: "Instagram API with Unified Login"
New Meta apps only offer **API setup with Unified login** (built on Facebook Login for Business). The creator signs in on Meta's own page with Instagram or Facebook; MODGUARD never sees a password.

Requirements:
* An **Instagram professional account** (Business or Creator). Personal accounts and Instagram test users cannot be used.
* The Meta app must belong to a **business portfolio**. No Facebook Page is needed.
* An **HTTPS** redirect URL. For local use, a free ngrok static domain works: `ngrok http --url=<your-domain>.ngrok-free.app 8000`.

Steps:
1. At https://developers.facebook.com, create an app, link it to your business portfolio and add the **Instagram** use case. Open **API setup with Unified login**.
2. **Configure your app → Create new configuration.** The default configuration is fine: it requests an Instagram account and permissions including `instagram_basic` and `instagram_manage_comments`, which is all MODGUARD uses. Click **Use this configuration**.
3. In **Redirect URL**, enter `https://<your-domain>.ngrok-free.app/api/oauth/instagram/callback` and save.
4. Copy the **Login URL** shown. The number after `config_id=` is your configuration ID.
5. **Generate access tokens → Add account**: invite your Instagram account as an **Instagram Tester**, then accept it on instagram.com → Settings → Website permissions → Apps and websites → Tester invites.
6. Put these in `backend/.env`, then restart the backend:
   * `META_APP_ID` and `META_APP_SECRET`: from **App settings → Basic**. These are the Meta app's ID and secret, *not* the "Instagram app ID".
   * `INSTAGRAM_CONFIG_ID`: from step 4.
   * `INSTAGRAM_REDIRECT_URI`: exactly the URL from step 3.
7. Keep ngrok running while you connect Instagram on **Connected Accounts**.

Token handling:
* Meta returns a Business Integration System User access token. With the default configuration it does not expire.
* It stops working if you remove MODGUARD from your Instagram settings or move the account to another business; MODGUARD then asks you to reconnect.
* The token is stored Fernet-encrypted and never sent to the browser.
* Accounts without a role on the Meta app need Meta **App Review** (Advanced Access) before they can connect.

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
* CORS is restricted to `CORS_ORIGINS`, and basic security headers are set.
* Moderation requests are rejected unless `confirm=true`, and the UI always shows a confirmation dialog first.

---

## Limitations and honesty notes
* **The fallback analyzer is rule-based.** It is transparent (it lists its signals) and handles the required examples, but **its accuracy has not been measured** on a labelled dataset. Use Gemini for real moderation.
* **Tamil and Tanglish support** is a small hand-built lexicon plus Gemini's multilingual ability. It has not been evaluated for accuracy.
* **Instagram and YouTube OAuth, fetching and moderation** are implemented against the official API documentation but **untested with real credentials**. Expect small fixes during first real use, such as API version or field changes.
* **Pattern detection** uses heuristics: near-duplicate text, time windows and repeat counts. It reports *evidence levels*, never intent.
* There is no email service, so the password-reset link is only shown on screen in development mode.
* Live sync runs while the app is open in a browser tab; there is no background worker syncing when nobody is signed in.
