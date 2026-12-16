
# ModGuard — Dataset Inspection Report

## 1. Project Scope

The first ML milestone focuses on:
- Tamil/Tanglish offensive-language detection
- English offensive-language detection
- YouTube spam detection

Postponed:
- Kannada and Malayalam
- Instagram integration

The existing ModGuard application and its creator-confirmation workflow must be preserved.

## 2. Dataset Inventory

### Dataset 1: DravidianCodeMix (Tamil)

Source: DravidianCodeMix-2020

Files:
- tamil_offensive_full_train.csv
- tamil_offensive_full_dev.csv
- tamil_offensive_full_test.csv

Rows:
- Training: 35,139
- Development: 4,388
- Testing: 4,392
- Total: 43,919

Labels:
- Not_offensive
- Offensive_Untargetede
- Offensive_Targeted_Insult_Group
- Offensive_Targeted_Insult_Individual
- Offensive_Targeted_Insult_Other
- not-Tamil

Important: The not-Tamil category must not automatically be mapped to non-offensive.

### Dataset 2: OLID (English)

Source: Offensive Language Identification Dataset

Files:
- olid-training-v1.0.tsv
- testset-levela.tsv
- labels-levela.csv

Rows:
- Training: 13,240
- Testing: 860

Training Level A labels:
- NOT: 8,840
- OFF: 4,400

Test labels:
- NOT: 620
- OFF: 240

Important: Test tweets and gold labels both contain 860 rows. ID-to-label alignment must be verified before evaluation.

### Dataset 3: YouTube Spam Collection

Files:
- Youtube01-Psy.csv
- Youtube02-KatyPerry.csv
- Youtube03-LMFAO.csv
- Youtube04-Eminem.csv
- Youtube05-Shakira.csv

Total rows: 1,956

Labels:
- 1: Spam (1,005)
- 0: Ham / legitimate (951)

This dataset will be used for a separate spam-classification model.

## 3. Current Status

Dataset archive inspection completed. Label mapping (§4) approved.

Data quality checks done (§6). Baseline models trained; see `ML_RESULTS.md`.

Raw archives: `data/raw/dravidiancodemix/DravidianCodeMix-2020.zip`, `data/raw/olid/olid.zip`, `data/raw/youtube_spam/youtube+spam+collection.zip` (all gitignored).

## 4. Label Mapping (Approved)

### 4.1 Tamil/Tanglish Offensive Detection

| Original label | Proposed label |
|---|---|
| Not_offensive | NOT_OFFENSIVE |
| Offensive_Untargetede | OFFENSIVE |
| Offensive_Targeted_Insult_Group | OFFENSIVE |
| Offensive_Targeted_Insult_Individual | OFFENSIVE |
| Offensive_Targeted_Insult_Other | OFFENSIVE |
| not-Tamil | EXCLUDE FROM INITIAL TAMIL TRAINING |

The four offensive categories will initially be combined into one binary offensive class.

The not-Tamil category will be investigated separately. It must not be treated as non-offensive.

### 4.2 English Offensive Detection (OLID)

| Original label | Proposed label |
|---|---|
| NOT | NOT_OFFENSIVE |
| OFF | OFFENSIVE |

Use Level A for the initial binary classifier.

Levels B and C are not required for the first milestone.

Verify test tweet IDs against gold-label IDs before evaluation.

### 4.3 YouTube Spam Detection

| Original label | Proposed label |
|---|---|
| 0 | NOT_SPAM |
| 1 | SPAM |

Keep spam detection separate from offensive-language detection.

## 5. Model Strategy (Implemented, see ML_RESULTS.md)

### Offensive-language classifier
- TF-IDF using character n-grams.
- Logistic Regression.
- Class balancing where appropriate.
- Evaluate Tamil/Tanglish and English separately.

### Spam classifier
- Separate TF-IDF + Logistic Regression baseline.
- Evaluate using appropriate train/test splits.
- Check for duplicates and leakage across video files.

### Evaluation
Report:
- Precision
- Recall
- F1-score
- Confusion matrix
- Per-class performance

No model training or backend integration should begin until the dataset preparation and mapping decisions are reviewed and approved.

## 6. Data Quality Checks (Done)

Script: `scripts/check_data_quality.py` → `data/processed/quality_report.json`.
"Duplicate" = same text after case-folding and whitespace squeezing (also checked after `normalise()`).

### Tamil/Tanglish
- [x] IDs: the files have no IDs; stable row IDs `ta-{split}-{line}` were assigned. All unique.
- [x] Missing or empty comments: 0. Missing labels: 0. Every line has exactly 2 tabs.
- [x] Label consistency: same 6 labels in all three splits; no unexpected labels.
- [x] Duplicates within splits: train 298 extra copies (15 sets with conflicting labels), dev 11 (0), test 11 (2).
- [x] Duplicates across splits: train∩test 73 texts (75 mapped test rows, 1.8%), train∩dev 63, dev∩test 12. **Official splits not changed**; ML_RESULTS reports test scores with and without the overlap.
- [x] not-Tamil: 1,454 / 172 / 160 rows (train/dev/test). 0.3% contain Tamil script. Hand-checked samples are Hindi, Malayalam, Malay and English, not Tamil. Excluded from training and evaluation as approved.
- [x] Original splits preserved.

### English (OLID)
- [x] Test tweet IDs vs gold-label IDs: 860 / 860, both unique, same ID set **and same order**. Joined on ID (one-to-one validated).
- [x] Missing or empty tweets: 0. Missing labels: 0. Nothing becomes empty after normalisation.
- [x] Duplicates within: train 51 extra copies (82 after normalisation; 10 sets with conflicting labels), test 12 (1 conflicting).
- [x] Duplicates train∩test: 6 texts (6 test rows), no label conflicts.
- [x] Official train/test separation preserved. There is no official dev set, so a stratified 10% dev split (seed 42, duplicate texts kept together) was carved out of train for tuning.

### YouTube Spam
- [x] COMMENT_IDs: 3 IDs repeat, and each repeat is the same row twice (same video, text and label). The extra copies were dropped, leaving 1,953 rows.
- [x] Missing or empty comments: 0.
- [x] Class labels: only 0/1. 1,005 spam, 951 ham. Balanced within each video.
- [x] Duplicates: 1,683 duplicate groups. 70 groups have 2+ rows (343 rows). **25 groups span 2+ videos (227 rows).** No group has conflicting labels.
- [x] Split: leave-one-video-out (5 folds, deterministic). Any training comment whose duplicate group appears in the held-out video is removed, so no duplicate group crosses train/test.

### Preprocessing (`backend/ml/text.py::normalise`, used for all three datasets)
- HTML unescape; HTML tags removed (e.g. `<br />` in the spam set).
- Links → `<url>`, @mentions → `@user`. OLID's existing `@USER` and `URL` placeholders map to the same tokens, so training text matches real YouTube comments at inference time.
- Repeated placeholders are collapsed (`@USER @USER @USER` → `@user`). Whitespace squeezed. Case is left to the vectoriser.
- Processed files in `data/processed/` (gitignored) keep `text` (original), `text_norm`, `original_label` and `label`.

## 7. Implementation Constraints

- Preserve the existing ModGuard frontend and backend architecture.
- Do not rebuild the application.
- Do not remove the existing creator-confirmation requirement.
- Keep spam and offensive-language classification separate.
- Use only the approved datasets and label mappings.
- Do not commit or push changes without explicit approval.
- Keep raw datasets and trained model artifacts out of Git.
- Document model limitations and evaluation results.
