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
| Sign in with email **or username** + password, forgot/reset password | ✅ (in development the reset link is shown on screen because no email service is configured) |
| Light / dark mode (switch in the top bar, remembered per device) | ✅ |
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
                                             ├── Ingestion: Instagram API │ YouTube Data API v3 (manual fetch + server auto-sync every 10 min + browser sync every 5 min)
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

### Platform switch
The **All · Instagram · YouTube** switch in the top bar limits every page (overview, moderation queue, post analysis, harassment intelligence, community health and history) to the chosen platform. The choice is remembered on that device; a platform that is not connected cannot be selected. API: add `scope=instagram` or `scope=youtube` to `GET /api/comments`, `/api/posts`, `/api/dashboard`, `/api/analytics/health`, `/api/intelligence` and `/api/moderation/history`.

### Your data: disconnect, fresh start and reset
* **Disconnect** an account and MODGUARD deletes that platform's comments, posts and moderation history from its own database; every number for that platform goes back to 0. The other platform is not touched. (Comments on Instagram or YouTube themselves are not changed.)
* **Each sign-in starts fresh** unless you tick **Keep me signed in**. Without it, the session lives only in that browser tab and the previous analysis is cleared at sign-in. With it, you stay signed in on that device and your analysis is kept.
* **Settings → Reset analysis** clears all analysed data at any time. API: `POST /api/accounts/reset` (optional `platform=instagram|youtube`).

### Live sync
* **On the server:** while the backend is running, a background job syncs every connected account every `AUTO_SYNC_MINUTES` (default 10), even when nobody has MODGUARD open. Set it to `0` to turn it off. It skips accounts whose access has expired until they are reconnected.
* **In the browser:** while MODGUARD is open, it also calls `POST /api/accounts/sync` every 5 minutes and when you click the sync button, so new comments appear on screen quickly.
* The two never run at the same time for the same user; an overlapping request is skipped.
* Nothing is analysed until you choose a post or video in **Post Analysis** and press **Analyse**. After that, a sync checks only the posts you chose (up to 6 per platform), stores new comments and analyses them. A network error on one platform does not stop the other.
* YouTube quota: one sync costs about 8-10 units. With both running all day that is roughly 3,500 of the free 10,000 units/day.

### Analysis that looks after itself
* **Automatic AI retry:** if Gemini is slow, rate-limited or briefly down, the affected comments get a temporary rule-based analysis. Each background sync cycle re-sends up to 50 of those comments (only ones still waiting for your decision) to Gemini, so they get a full AI analysis without you pressing anything. Comments you already acted on are never changed.
* **Updates reach old comments:** every analysis is stamped with a version (`ANALYSIS_VERSION` in `analyzer.py`, raised whenever the rules or prompt change). Comments still waiting for your decision that were analysed by an older version are re-analysed automatically after each sync, so an improvement does not only apply to new comments.
* **Learns from your decisions:** when you approve something the AI wanted removed (or remove something it wanted kept, or decide one it left for review), your 12 most recent such decisions are sent to Gemini with each batch as examples of your standards. Only your own decisions are used for your own comments. This is prompt context, not model training, and its effect has not been measured.
* **Gemini free-tier limits:** requests are sent one at a time, at most `GEMINI_REQUESTS_PER_MINUTE` (default 8) per minute. If Google still answers "limit reached", MODGUARD does not retry into the limit: it pauses AI requests for the time Google asks (about an hour when the daily quota is used up), uses the built-in rules meanwhile and re-checks those comments with the AI afterwards. When the daily quota of `GEMINI_MODEL` is used up it tries `gemini-flash-lite-latest`, which has its own quota. Settings shows when the AI is paused and why.
* **Second opinion:** if Gemini calls a comment harmless but the built-in rules see a threat, hate speech, harassment or spam at medium severity or above, the AI's label is kept but the comment is marked for your review with a note that the rules disagree.
* **Visible health:** Settings → Integrations & AI engine shows the last successful AI analysis, the last AI error (for example an invalid key), how many comments are waiting for an AI retry, and how many of your decisions are being used as examples. API: `GET /api/analysis/status`.
* Limits: retries need the server to keep running and a working `GEMINI_API_KEY`; with an invalid key every comment stays on the built-in rules, and Settings says why.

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

Comments are sent in batches of up to 10 (3 at a time). A slow or failed request is retried in smaller pieces; if a batch still fails, only its comments use the rule-based analyzer, and the warning says how many. Batches use `ANALYSIS_BATCH_SIZE`, with a JSON response schema. If a request fails, that batch falls back to the rule-based analyzer, and the UI shows a warning.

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
   * Add your Google account as a **test user**. While the app is in *Testing*, **only listed test users can sign in with Google** (up to 100). To let anyone sign in with YouTube, publish the app and complete Google's verification for the `youtube.force-ssl` scope. Until then, other people can create a MODGUARD account with email/username + password.
   * Add the scopes `openid`, `email`, `profile` and `https://www.googleapis.com/auth/youtube.force-ssl`. `youtube.force-ssl` is a *sensitive* scope, so production use needs Google verification.
3. **Credentials → Create credentials → OAuth client ID → Web application**:
   * Authorized redirect URI: `http://localhost:8000/api/oauth/youtube/callback` (the value of `GOOGLE_REDIRECT_URI`).
4. Copy the Client ID and Secret into `backend/.env`:
   * `GOOGLE_CLIENT_ID`
   * `GOOGLE_CLIENT_SECRET`
5. Google always shows its account chooser (`prompt=select_account`), so people can pick **Use another account** on a device where their Gmail is not saved.
6. The flow uses PKCE and `access_type=offline` to get a refresh token. Tokens are encrypted at rest, refreshed automatically and revoked when you disconnect.

**Capabilities:**
* List your channel's uploads and read comment threads (1 quota unit per page).
* `comments.setModerationStatus`: **Hold for review** or **Reject** (50 units per call).
* Rejected comments *may* be restorable from YouTube Studio. This is not guaranteed.
* The default quota is 10,000 units/day.
* MODGUARD only moderates videos that belong to the connected channel.

---

## Deploying so anyone can use it

Running on your laptop, MODGUARD is only reachable by you. Letting anyone sign in takes three things, and only the first is code.

### 1. Put MODGUARD online
The repository's `Dockerfile` builds the website and the API into one container, served from one HTTPS address. Any host that runs a Dockerfile works (Render, Railway, Fly.io, Koyeb, a VPS).

1. Create a PostgreSQL database. Free options include Neon and Supabase. Many hosts restart containers and wipe local files, so SQLite is not suitable online.
2. Create a web service from this GitHub repository, using the Dockerfile.
3. Set these environment variables on the host (never commit them):
   * `APP_ENV=production`
   * `SECRET_KEY` (48+ random characters; the server refuses to start without a strong one)
   * `TOKEN_ENCRYPTION_KEY` (a Fernet key) so stored platform tokens survive a `SECRET_KEY` change
   * `DATABASE_URL` (the `postgres://...` URL your database gives you works as is)
   * `PUBLIC_URL` (your service's HTTPS address), `CONTACT_EMAIL`, `OPERATOR_NAME`
   * `GEMINI_API_KEY`, and the `META_*`, `INSTAGRAM_CONFIG_ID`, `GOOGLE_*` and `SMTP_*` values
4. In Meta and Google, change the redirect URLs to `https://<your address>/api/oauth/instagram/callback` and `https://<your address>/api/oauth/youtube/callback`.
5. Free plans that "sleep" when idle also pause the background auto-sync. Use an always-on plan if comments must keep syncing while nobody visits.

Tested: the image builds; it refuses to start in production without a strong `SECRET_KEY`; with one, it ran against PostgreSQL 16 and served the website, API and legal pages. The whole test suite also passes on PostgreSQL. It has **not yet been deployed to a real host**.

### 2. Meta App Review (so any Instagram account can connect)
Until then, only Instagram accounts added as testers in your Meta app can connect; everyone else sees "App not active".
* In the Meta app dashboard, fill in **App settings → Basic**: app icon, category, Privacy policy URL (`/privacy`), Terms of service URL (`/terms`) and User data deletion → Data deletion instructions URL (`/data-deletion`).
* Complete **Business verification** for your business portfolio.
* Request **Advanced Access** for `instagram_basic` and `instagram_manage_comments` through **App Review**. For each permission, explain how MODGUARD uses it and attach a screen recording of the flow (connect Instagram, sync, review a flagged comment, hide it).
* When approved, switch the app to **Live**. Review typically takes days to a few weeks.

### 3. Google verification (so any Google account can sign in with YouTube)
Until then, only listed test users can sign in (up to 100); others are blocked by Google.
* Google requires an **authorized domain you own**, verified in Google Search Console. A free subdomain of a hosting provider cannot be verified, so you need your own domain (about $10/year) pointed at the service.
* In the OAuth consent screen, add the homepage, privacy policy and terms links, then **Publish app** and submit for verification. `youtube.force-ssl` is a sensitive scope, so Google asks for a demo video and a justification.

Email/username + password sign-in works for everyone as soon as the site is online. Set up `SMTP_*` so "Forgot password" can email reset links.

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
* **The fallback analyzer is rule-based.** It is transparent (it lists its signals). It now recognises sarcasm, jokes, backhanded compliments and indirect put-downs written in plain English, checked against 103 hand-written tricky examples in `backend/tests/tricky_cases.py` (including masked swearing like `f*ck`, emoji-only comments and Tanglish elongations like `arumaii`). On the second batch of 30, written before its rules were tuned, it first scored 21/30 with no friendly comment flagged as harassment; it now passes all 103. These are developer-written examples, **not a measured accuracy on real comments**. Rules cannot understand context the way Gemini can, so use Gemini for real moderation.
* **The Gemini prompt** spells out sarcasm, jokes, backhanded compliments and indirect harm with examples, and includes each comment's post title. It has not been evaluated on a labelled dataset.
* **Tamil and Tanglish support** is a small hand-built lexicon plus Gemini's multilingual ability. It has not been evaluated for accuracy.
* **Instagram and YouTube OAuth, fetching and moderation** are implemented against the official API documentation but **untested with real credentials**. Expect small fixes during first real use, such as API version or field changes.
* **Pattern detection** uses heuristics: near-duplicate text, time windows and repeat counts. It reports *evidence levels*, never intent.
* Password-reset emails need `SMTP_*` settings. Without them, the reset link is only shown on screen in local development.
* The background sync runs inside the backend process: if the backend is stopped, nothing syncs. For an always-on service, deploy the backend to a server.
* Instagram sign-in only works for accounts with a role on your Meta app until it passes Meta App Review; Google sign-in only works for listed test users until the app is verified. Email/username + password sign-in works for everyone.
