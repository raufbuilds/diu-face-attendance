# Face-Recognition 5-Fold Evaluation

## Purpose

The evaluation measures the recognition method already used by the Flask application:

1. Use the stored Facenet512 embeddings.
2. Build a mean template from training embeddings.
3. Compare held-out embeddings using cosine distance.
4. Use each person's embeddings across person-level 5-fold cross-validation.
5. Tune the cosine-distance threshold inside calibration folds.
6. Report classification and biometric verification metrics.

## Implementation

- Evaluation script: [backend/evaluation.py](backend/evaluation.py)
- Unit tests: [backend/tests/test_evaluation.py](backend/tests/test_evaluation.py)
- Notebook: [backend/notebooks/face_recognition_evaluation.ipynb](backend/notebooks/face_recognition_evaluation.ipynb)
- Generated CSV: [backend/evaluation_output/five_fold_metrics.csv](backend/evaluation_output/five_fold_metrics.csv)
- Generated JSON: [backend/evaluation_output/five_fold_metrics.json](backend/evaluation_output/five_fold_metrics.json)
- ROC image: [backend/evaluation_output/five_fold_roc.png](backend/evaluation_output/five_fold_roc.png)

## Fold Workflow

```mermaid
flowchart TD
    A[Five or more embeddings per student] --> B[Deterministic person-level 5-fold split]
    B --> C[For each fold]
    C --> D[Four folds become training templates]
    D --> E[Generate leave-one-out genuine calibration pairs]
    D --> F[Generate genuine-impostor calibration pairs]
    E --> G[Select threshold at smallest FAR-FRR gap]
    F --> G
    G --> H[Test held-out embeddings against all student templates]
    H --> I[Accuracy, Precision, Recall, F1]
    H --> J[FAR, FRR, ROC-AUC, EER]
    I --> K[Fold summary]
    J --> K
    K --> L[Pooled results and recommended threshold]
```

```mermaid
sequenceDiagram
    participant E as Evaluator
    participant DB as MongoDB
    participant CV as 5-Fold Engine
    participant M as Metrics

    E->>DB: Load students with at least five embeddings
    DB-->>E: Student ID and Facenet512 vectors
    E->>CV: Split embeddings person-wise
    loop 5 folds
        CV->>CV: Build training mean templates
        CV->>CV: Build genuine/impostor calibration pairs
        CV->>CV: Select cosine threshold
        CV->>CV: Test held-out genuine/impostor pairs
        CV->>M: Calculate fold metrics
    end
    M-->>E: Mean, standard deviation, pooled EER, threshold
    E->>E: Write JSON, CSV, and ROC plot
```

## Real Results

The evaluation was run against the registered MongoDB embeddings on 26 December 2026.

| Metric | Mean |
|---|---:|
| Students evaluated | 4 |
| Embeddings evaluated | 20 |
| Accuracy | 87.50% |
| Precision | 72.76% |
| Recall | 90.00% |
| F1-score | 78.80% |
| FAR | 13.33% |
| FRR | 10.00% |
| ROC-AUC | 98.33% |
| Pooled EER | 5.00% |

The recommended cosine-distance threshold is **0.43543113737731887**. It is now represented in:

- `backend/.env.example`
- the local `backend/.env`

## Interpretation

- The ROC-AUC of `98.33%` indicates strong separation in this small registered dataset.
- The pooled EER of `5.00%` means the genuine/impostor score distributions cross near a 5% error level.
- Accuracy and FAR/FRR are usable as screening results, not proof of production-grade performance.
- Precision is lower than recall because impostor decisions are more sensitive under this small dataset.
- The dataset contains 20 embeddings from four students, so the measured result may not generalize to unseen lighting, cameras, poses, or people.

## Run the Evaluation

```powershell
cd backend
.\.venv\Scripts\python.exe evaluation.py --output evaluation_output
```

Run the tests:

```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Improve the Metrics

For higher and more reliable production accuracy:

1. Collect at least 20-50 embeddings per student across multiple sessions.
2. Include multiple lighting conditions and camera devices.
3. Include left/right/up/down poses and normal neutral poses.
4. Keep varied unseen subjects as negative test data.
5. Re-run 5-fold evaluation after adding data.
6. Use a separate holdout dataset that is not used for threshold tuning.
7. Report confidence intervals or repeated cross-validation.
8. Consider a trained classifier only after a larger labeled face dataset is available.
