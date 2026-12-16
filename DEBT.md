# ModGuard — DEBT ledger

States: **OPEN** (unresolved question) · **BET** (assumption we're running with, must be checked) · **RECORDED** (known shortcut, accepted for now) · **PAID** (resolved)

| # | State | Item | How we'll settle it |
|---|---|---|---|
| 1 | BET | DravidianCodeMix offensive set has the labels in SPEC 5.2 (Not_offensive, Untargeted, Targeted Individual/Group/Other) and they're good enough to train on | Load it Day 1, print label counts, read 20 random rows by hand; update SPEC 5.2 if different |
| 2 | RECORDED | No "threat" label in the dataset; threat comes only from rules + Gemini | SPEC 5.2; report it as a limitation |
| 3 | BET | Char n-grams handle Tanglish spelling variation better than word n-grams | Compare both on the validation set, Day 2 |
| 4 | OPEN | Uncertainty band thresholds (LOW / HIGH) for sending to Gemini | Sweep on validation set Day 2 (SPEC 5.1); save in config.py |
| 5 | BET | Gemini can tell friendly teasing from real harassment in Tanglish | Test on the 30 tricky messages, Day 4 |
| 6 | OPEN | Jev AI API access and pricing | Verify Day 1; if unavailable, drop to future work |
| 7 | RECORDED | Pre-send blocking only works inside ModGuard's own chat, not real WhatsApp | State clearly in demo and report |
| 8 | RECORDED | Images (including manipulated/intimate images) out of scope | Mention StopNCII as existing solution; future work |
| 9 | RECORDED | Posting restriction is simulated (mute flag in SQLite), not real enforcement | Explain in demo |
| 10 | BET | 3 counted flags in a rolling 24h window (dismissed flags excluded) is a sensible repetition rule | Defined in SPEC 5.4; values in config.py; justify in report |
| 16 | BET | The risk table in SPEC 5.3 (e.g. targeted harassment = high) matches what moderators expect | Ask the BGU faculty / a student admin to sanity-check it |
| 11 | OPEN | Context-aware detection: do we pass previous messages to Gemini in v1? | Decide Day 3; default = single message only |
| 12 | RECORDED | Synthetic test messages are written by us; model may learn our writing style | Different teammate writes tricky set than training extras |
| 13 | OPEN | n8n vs plain Python for moderator alerts | Only if Day 3 goal met; else skip |
| 14 | BET | Gemini free tier is enough for the evaluation (~300 calls) | Track call count in log |
| 15 | OPEN | Do we need FastAPI at all, or is Streamlit alone enough? | Only add if n8n needs an endpoint |
