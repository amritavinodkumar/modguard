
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

Dataset archive inspection completed.

No ML models have been trained yet.

## 4. Proposed Label Mapping (Pending Approval)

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

## 5. Proposed Model Strategy (Not Implemented)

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

## 6. Data Quality Checks (Pending)

Before training, verify the following:

### Tamil/Tanglish
- [ ] Check duplicate comments across train, dev and test splits.
- [ ] Check missing or empty comments.
- [ ] Verify label consistency across all splits.
- [ ] Investigate the not-Tamil category.
- [ ] Preserve the original dataset splits.

### English (OLID)
- [ ] Verify tweet IDs match gold-label IDs.
- [ ] Check duplicate tweets across training and test.
- [ ] Check missing or empty tweets.
- [ ] Preserve the official training and test separation.

### YouTube Spam
- [ ] Check duplicate comments across all five CSV files.
- [ ] Check missing or empty comments.
- [ ] Verify class labels.
- [ ] Create a reproducible train/validation/test split.
- [ ] Prevent duplicate comments from appearing across splits.

## 7. Implementation Constraints

- Preserve the existing ModGuard frontend and backend architecture.
- Do not rebuild the application.
- Do not remove the existing creator-confirmation requirement.
- Keep spam and offensive-language classification separate.
- Use only the approved datasets and label mappings.
- Do not commit or push changes without explicit approval.
- Keep raw datasets and trained model artifacts out of Git.
- Document model limitations and evaluation results.
