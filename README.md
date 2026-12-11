# DraftEdge: Dota 2 Draft Win Prediction

DraftEdge trains a patch-specific model to estimate Radiant's win probability
from the ten selected heroes. Match data is collected from OpenDota and limited
to ranked Divine matches (average rank tier 70-79), completed balanced game
modes, and complete five-versus-five drafts. Data and generated model files are
kept out of Git.

## Requirements

- Python 3.10 or newer
- OpenDota API access

Create and activate a virtual environment, then install dependencies:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Reproduce the pipeline

1. Fetch 3,000 usable ranked Divine match records. Collection pages backward
   through OpenDota's public matches; recent live games and incomplete drafts
   are discarded.

   ```powershell
   python src/fetch_data.py --matches 3000 --min-rank 70 --max-rank 79 --out data/raw
   ```

2. Fetch full details for the collected matches. Each detail request is
   rate-limited; 3,000 matches can take about an hour at the default 1.2-second
   pause, and API availability or detail completeness may reduce the final
   sample.

   ```powershell
   $matches = Get-ChildItem data/raw/public_matches_*.csv |
       Sort-Object LastWriteTime -Descending |
       Select-Object -First 1
   python src/fetch_match_details.py --input $matches.FullName --limit 3000 --min-rank 70 --max-rank 79
   ```

   The detail script prints the patch counts. Select a patch with sufficient
   rows and inspect the class counts before training:

   ```powershell
   python -c "import pandas as pd; d=pd.read_csv('data/raw/details/match_features.csv'); print(d['patch'].value_counts(dropna=False).sort_index()); print(d.groupby('patch')['radiant_win'].value_counts(dropna=False).sort_index())"
   ```

3. Build the one-patch feature table using the patch ID you chose above:

   ```powershell
   python src/feature_engineering.py --input data/raw/details/match_features.csv --patch <PATCH_ID>
   ```

4. Compare a logistic-regression baseline with eight XGBoost parameter
   combinations. Five-fold stratified cross-validation reports accuracy and
   ROC-AUC for both models and selects XGBoost by mean ROC-AUC on the training
   partition; a separate stratified holdout reports final metrics.

   ```powershell
   python src/train_model.py --input data/processed/model_dataset.csv --cv-folds 5
   ```

   The script writes metrics to `reports/model_metrics.json`, feature
   importances to `reports/feature_importance.csv`, and the deployable model to
   `models/draft_win_model.joblib`.

5. Estimate a draft probability with five distinct numeric hero IDs per side:

   ```powershell
   python src/predict_draft.py --radiant 1,2,3,4,5 --dire 6,7,8,9,10
   ```

   Hero IDs must occur in the training data. The output is a draft-only model
   estimate, not a calibrated betting forecast or an in-game prediction.

6. Generate the thesis report using the official SST template file:

   ```powershell
   python src/generate_report.py --template "<path to SST Thesis Project Template - Bachelors.docx>" --candidate-name "<candidate name>" --registration-number "<registration number>" --supervisor-name "<supervisor name>"
   ```

   This writes `reports/DraftEdge_Thesis_Report.docx`. It reads the saved
   metrics and current data files; update the table of contents in Word before
   submission and verify the candidate declaration/acknowledgements.

Run the focused checks for match filtering and feature extraction with:

```powershell
python -m unittest discover -s tests -v
```

## Observed run

The completed collection fetched 3,000 public-match records. The detail
pipeline retained 2,914 complete matches, all tagged patch 61; the final
single-patch table contained 1,473 Radiant wins and 1,441 Dire wins. The
selected XGBoost settings were `max_depth=3`, `n_estimators=100`, and
`learning_rate=0.05`.

| Model/evaluation | Accuracy | ROC-AUC |
| --- | ---: | ---: |
| XGBoost, 5-fold CV mean ± SD | 0.544 ± 0.020 | 0.548 ± 0.036 |
| XGBoost, held-out 20% | 0.540 | 0.545 |
| Logistic regression, 5-fold CV mean ± SD | 0.520 ± 0.015 | 0.538 ± 0.017 |
| Logistic regression, held-out 20% | 0.539 | 0.553 |

These scores indicate modest discrimination close to chance. Logistic
regression slightly exceeded XGBoost on held-out ROC-AUC; no statistical
significance or practical advantage is established. The figures describe this
collected sample only. Raw match data and model binaries are not included in
the repository, and future API data or patches may yield different results.

## Method and interpretation

Hero picks are represented as separate Radiant and Dire binary features. The
deployed model intentionally uses draft features only: ten-minute gold/XP
features are post-draft information and cannot be supplied by this interface.
When OpenDota lacks complete ten-minute timelines those measurements remain
missing rather than being imputed as zero. Match duration is excluded because
it is only known after the result.

The reported holdout is reserved from hyperparameter selection. Cross-validation
scores are calculated on the training partition, so the selected configuration
is not chosen using holdout labels. All reported performance is conditional on
the selected patch, Divine rank tier, OpenDota coverage, and the final usable
sample. Hero balance and draft conventions change across patches.

## Data integrity and reproducibility

The collectors reject matches with fewer than ten distinct heroes, unbalanced
or non-ranked modes, incomplete drafts, or duration under ten minutes. They
also avoid treating absent gold/XP timelines as zero. These controls address
known defects in the initial 468-row extract, where 424 rows had only four
Radiant heroes, no Dire heroes, and mostly represented active, very short
matches. Do not use metrics from that initial extract.

Raw API data, generated feature tables, model binaries, and the personalized
thesis DOCX are ignored by Git. The metrics and feature-importance outputs are
retained for reproducibility; generate the report locally with your candidate
and supervisor details. Consult OpenDota's API documentation for endpoint and
availability details: <https://docs.opendota.com/>.
