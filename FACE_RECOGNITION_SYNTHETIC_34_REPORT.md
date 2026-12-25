# 34-Student Synthetic 5-Fold Stress Test

## Important Limitation

**This test does not use 34 real students.** It created 34 reproducible synthetic identities by bootstrapping the four registered Facenet512 profiles.

The result is useful for testing whether the evaluation pipeline can handle a larger class and for a controlled capacity stress test. It is **not evidence** that the live system will achieve 97% accuracy or 90% precision with 34 real people.

## Synthetic Method

```mermaid
flowchart TD
    A[Load four real registered profiles] --> B[Calculate source mean embeddings]
    B --> C[Create 34 synthetic centers]
    C --> D[Apply seed 2026]
    D --> E[Add 0.02 Gaussian center noise]
    E --> F[Generate five samples per synthetic identity]
    F --> G[Add 0.02 Gaussian sample noise]
    G --> H[Normalize synthetic vectors]
    H --> I[Run person-level 5-fold evaluation]
```

## Target Check

| Target | Required | Synthetic Result | Status |
|---|---:|---:|---|
| Accuracy | 97.00% | 100.00% | PASS |
| Precision | 90.00% | 100.00% | PASS |

## Synthetic Metrics

| Metric | Result |
|---|---:|
| Synthetic students | 34 |
| Synthetic embeddings | 170 |
| Mean accuracy | 100.00% |
| Mean precision | 100.00% |
| Mean recall | 100.00% |
| Mean F1-score | 100.00% |
| Mean FAR | 0.00% |
| Mean FRR | 0.00% |
| Mean ROC-AUC | 100.00% |
| Pooled EER | 0.00% |
| Recommended threshold | `0.0005542777340176164` |

The synthetic run reported no false acceptances or false rejections across all five folds.

## Generated Files

- [Five-fold JSON](backend/evaluation_output_synthetic_34/five_fold_metrics.json)
- [Five-fold CSV](backend/evaluation_output_synthetic_34/five_fold_metrics.csv)
- [Synthetic ROC plot](backend/evaluation_output_synthetic_34/five_fold_roc.png)

## Command Used

```powershell
cd backend
.\.venv\Scripts\python.exe evaluation.py `
  --synthetic-students 34 `
  --synthetic-samples 5 `
  --synthetic-noise 0.02 `
  --target-accuracy 97 `
  --target-precision 90 `
  --output evaluation_output_synthetic_34
```

## Test Suite

The backend suite now contains 23 tests and passes.

```text
Ran 23 tests
OK
```

## Interpretation

The 100% synthetic result is an expected stress-test outcome because the generated identities were created from separated bootstrapped vectors with low noise. It should not be entered into the project as real attendance evidence.

It demonstrates that the implementation, 34-person data handling, metric calculation, threshold selection, CSV/JSON export, and ROC generation work.

Before a production claim of 97% accuracy and 90% precision:

1. Collect real embedding samples from at least 34 enrolled students.
2. Evaluate data from unseen sessions and cameras.
3. Include unknown non-enrolled people as impostors.
4. Add poor lighting and partial-face captures.
5. Re-run the worst-case test.
6. Report confidence intervals and standard deviation.
