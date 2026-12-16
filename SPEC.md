# ModGuard — SPEC

**AI-Powered Cyberbullying Prevention and Rapid Intervention System**
Build with AI sprint (KCT × BGU), Dec 2026 · Team of 3 · 5 days

---

## 1. Problem

Student WhatsApp groups, college communities and class forums face cyberbullying, targeted harassment and threats, often in **Tamil, Tanglish and English mixed together**.

- Most moderation tools are English-first.
- Most stop at **detection + alert**. They don't stop the message before it spreads.
- Automated systems wrongly flag jokes, sarcasm and normal friendly teasing.

## 2. Goal

Build a prevention-first moderation system that:
1. checks a message **before it is sent** (inside ModGuard's own chat),
2. assigns a **risk level** (low / medium / high),
3. takes a **matching action** (allow / warn + suggest edit / block + alert moderator),
4. keeps a **human moderator** in charge of final decisions on serious cases.

## 3. Users

| User | Needs |
|---|---|
| Student (sender) | Gets warned before sending something harmful, can edit |
| Student (affected) | Can report harassment |
| Moderator / group admin | Sees a priority queue of serious incidents with evidence and an explanation |

## 4. Scope

### Must have (v1)
- **Detection** in Tamil script, Tanglish and English: offensive / not offensive, plus category (insult, threat, targeted harassment, other).
- **Risk level**: low / medium / high, based on category, confidence and repetition.
- **Pre-send check** in a ModGuard demo chat (Streamlit):
  - Low → message is sent
  - Medium → warning + suggested respectful rewrite; user can edit or send anyway
  - High → message is held (not posted) and the moderator is alerted
- **Explanation**: one plain sentence on why the message was flagged.
- **Moderator queue**: held/high-risk messages with label, risk, explanation, sender and timestamp. The moderator approves, dismisses or overrides.
- **Incident log** (SQLite): every check, route taken, latency and final decision.

### Should have
- **Victim report form**: a student reports a message, which goes into the moderator queue.
- **Repetition rule**: same sender flagged 3+ times in a session → risk raised one level and moderator alerted.
- **Posting restriction (simulated)**: a moderator can mute a sender in the demo chat.

### Stretch
- n8n workflow for moderator alerts (e.g. email or Telegram notification).
- Jev AI as a fast first-pass classifier (only if API access is confirmed).
- Context window: include the previous 3 messages when sending to Gemini.

### Out of scope (v1)
- Real WhatsApp integration. WhatsApp does not let third-party apps intercept messages before sending.
- Images, including manipulated or intimate images. Too sensitive to collect or test safely; StopNCII already covers known intimate images.
- Voice, video, OCR.
- Real student chats. Datasets and synthetic messages only.

## 5. Pipeline

```
User types message in ModGuard chat
  → 1. Rules (regex): threat words, slurs, kill/beat/leak patterns
  → 2. ML: TF-IDF + Logistic Regression (trained on DravidianCodeMix)
        p < LOW        → low risk (allow)
        p > HIGH       → flagged (risk from category)
        LOW ≤ p ≤ HIGH → uncertain ↓
  → 3. Gemini (only uncertain cases) → Pydantic output
  → 4. Decision engine: risk → action (allow / warn / hold + alert)
  → 5. SQLite log → moderator queue → Streamlit dashboard
```

Rules flag and route. They never silently block alone; a threat rule sends the message to the moderator.

### 5.1 Thresholds (LOW / HIGH)

LOW and HIGH are **not chosen by hand**. On Day 2 we sweep pairs of values on the **validation set** and pick the pair that keeps validation F1 close to the best while sending the fewest messages to Gemini. The chosen values are saved in `config.py` and reported. The test set is never used for this.

### 5.2 How the category is decided

The ML model is trained on DravidianCodeMix's own labels (to be confirmed on Day 1, see DEBT #1):

| Dataset label | ModGuard category |
|---|---|
| Not_offensive | none |
| Offensive_Untargeted | insult (general abuse) |
| Offensive_Targeted_Insult_Individual | targeted_harassment |
| Offensive_Targeted_Insult_Group | targeted_harassment |
| Offensive_Targeted_Insult_Other | other |
| not-Tamil | dropped |

**Threat** is not in the dataset, so it comes from:
1. **Rules** (threat patterns like kill, beat, "leak your photos", Tanglish equivalents) → category = threat
2. **Gemini** for uncertain messages

If rules and ML disagree, the more serious category wins and the message goes to the moderator.

### 5.3 Risk level

| Condition | Risk |
|---|---|
| category = none | low |
| insult / other | medium (warn + suggest rewrite) |
| any flag where the final confidence is low (Gemini says needs_human_review) | also sent to the moderator queue |
| targeted_harassment | high |
| threat (any confidence) | high |
| repetition rule triggered | raised one level |

### 5.4 Repetition rule

- **Window:** rolling 24 hours per sender (in the demo, "24h" can be shortened to the current app session for testing).
- **What counts:** messages the system rated **medium or high**, plus moderator-**confirmed** flags.
- **What doesn't count:** flags the moderator **dismissed** (false positives). They are removed from the count.
- **Trigger:** 3 or more counted flags inside the window → the sender's next flagged message is raised one risk level and the moderator is alerted.
- **Reset:** a flag drops out of the count once it is older than 24 hours.
- The threshold (3) and window (24h) are values in `config.py`.

## 6. LLM output schema (Pydantic)

```python
class ModerationResult(BaseModel):
    is_harmful: bool
    category: Literal["none", "insult", "threat", "targeted_harassment", "other"]
    risk: Literal["low", "medium", "high"]
    confidence: float          # 0.0 - 1.0
    explanation: str           # one simple sentence
    needs_human_review: bool
    suggested_rewrite: str | None  # never for threats or high risk
```

## 7. Data

- **DravidianCodeMix (Tamil-English)**: offensive-language labels; used to train the TF-IDF + LR model.
- **Synthetic set (~100)**: written by the team, covering friendly teasing, sarcasm, real threats and targeted harassment in Tamil, Tanglish and English.
- **Tricky set (30)**: jokes vs real harm. **Labelled before any testing.**
- Split: train 70 / validation 15 / test 15. The test set is never used for tuning.

## 8. Research question

> Can a rules + ML + LLM pipeline detect harmful Tamil/Tanglish/English messages about as well as Gemini alone, while sending fewer messages to the LLM and responding faster?

## 9. Evaluation

| What | How |
|---|---|
| Detection | Per-label precision / recall / F1, confusion matrix |
| Jokes vs harm | Accuracy on the 30 tricky messages; false positives reported |
| Efficiency | % of messages sent to Gemini, average latency per route |
| Baseline | Same test set through Gemini alone |
| n-grams | Char n-grams vs word n-grams for Tanglish |

Report false positives **and** false negatives honestly.

## 10. Tech stack

| Layer | Tool |
|---|---|
| Language | Python 3.11 |
| Data | pandas |
| Rules | `re` (regex) |
| ML | scikit-learn: TfidfVectorizer + LogisticRegression (`class_weight="balanced"`) |
| LLM | Gemini API (Flash model) + Pydantic |
| Storage | SQLite |
| UI | Streamlit (demo chat + moderator dashboard) |
| API (optional) | FastAPI, only if n8n needs an endpoint |
| Alerts (stretch) | n8n |
| Version control | Git + GitHub |

## 11. Safety and ethics

- **The AI never makes the final decision** on serious cases; the moderator does.
- No suggested rewrites for threats or high-risk messages.
- No real student chats; no personal data.
- API keys only in `.env`, which is listed in `.gitignore`. Never push secrets.

## 12. Team roles

| Person | Owns |
|---|---|
| Renita | Gemini + Pydantic, decision engine, explanation/rewrite, Gemini-alone baseline |
| Amrita | Data, rules, TF-IDF + LR, metrics |
| Teammate 3 | Streamlit chat + moderator dashboard, SQLite log, demo |

## 13. Day plan

| Day | Deliverable |
|---|---|
| 1 | SPEC + DEBT, repo, data loaded, labels defined, tricky set written |
| 2 | Rules + TF-IDF/LR baseline + metrics; tune LOW/HIGH on validation set |
| 3 | End-to-end: chat → pipeline → action → log (Gemini included) |
| 4 | Moderator queue, report form, repetition rule, evaluation vs Gemini-alone |
| 5 | Fix bugs, results charts, demo + presentation |

**Rule:** a basic end-to-end version must work by the end of Day 3 before any stretch feature is started.

## 14. Repo layout

```
modguard/
├── SPEC.md
├── DEBT.md
├── README.md
├── .gitignore
├── .env.example
├── requirements.txt
├── data/            # datasets (raw files not committed if large)
├── src/
│   ├── config.py      # thresholds, repetition window
│   ├── rules.py
│   ├── classifier.py
│   ├── llm.py
│   ├── decision.py
│   └── db.py
├── app/
│   └── streamlit_app.py
├── eval/
│   └── evaluate.py
└── tests/
```
