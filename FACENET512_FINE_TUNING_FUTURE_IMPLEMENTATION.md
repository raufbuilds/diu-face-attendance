# Facenet512 Fine-Tuning: Future Implementation Plan

## Status

**Future implementation. Not implemented in the current application.**

The current web recognition system:

- Uses pretrained Facenet512 weights supplied through DeepFace.
- Does not update Facenet512 neural-network weights.
- Builds per-student mean embedding centroids from registered face samples.
- Uses 5-fold cross-validation to evaluate recognition and calibrate the cosine-distance threshold.
- Uses `backend/trained_recognition_model.json` for application-level recognition templates.

Facenet512 fine-tuning may be introduced later, but only after sufficient real, varied, consented enrollment data is available.

---

## Objective

Adapt the pretrained face embedding space to the institution's enrolled population while preserving:

- Identity separation.
- Unknown-person rejection.
- Acceptable false accept and false reject rates.
- Privacy and consent controls.
- A safe rollback to pretrained Facenet512.

Fine-tuning should improve embedding representation. It must not merely memorize the registered students.

---

## Why Fine-Tuning Is Deferred

Fine-tuning the current small dataset is unlikely to provide reliable generalisation.

The observed real-data pilot has only:

- Four registered students.
- Twenty stored embeddings.
- Five embeddings per student.
- No independent unseen-session test evidence.

With such limited data, fine-tuning can:

- Memorise student examples.
- Overfit camera and lighting conditions.
- Reduce unknown-person rejection.
- Produce misleading 5-fold accuracy.
- Require a larger GPU and retraining infrastructure.

```mermaid
flowchart TD
    A[Current pretrained Facenet512] --> B[Registered student embeddings]
    B --> C[Mean centroid templates]
    C --> D[Calibrated cosine threshold]
    D --> E[Current recognition system]

    F[Future fine-tuning] --> G[Require real diverse data]
    G --> H[Person-level training/validation split]
    H --> I[Triplet or ArcFace-style training]
    I --> J[Independent unseen-person testing]
    J --> K{Meets safety gates?}
    K -->|Yes| L[Deploy fine-tuned model]
    K -->|No| M[Keep pretrained model]
```

---

## Recommended Fine-Tuning Method

Use metric-learning fine-tuning rather than directly training a fixed student classifier.

### Recommended loss strategies

1. **Triplet loss**
   - Pull an anchor and positive embedding together.
   - Push an anchor and negative embedding apart.
   - Requires careful mining of difficult positive and negative pairs.

2. **ArcFace or similar angular margin loss**
   - Learns class separation in an angular embedding space.
   - Usually requires enough identities and examples per identity.
   - Less suitable for a small four-student pilot.

3. **Contrastive or supervised contrastive loss**
   - Useful for paired same-person and different-person data.
   - More robust to embedding comparison at deployment.

Triplet or supervised contrastive loss is preferred initially because the system already performs embedding comparison.

---

## Data Requirements

Fine-tuning should begin only after institutionally approved data collection.

| Requirement | Minimum planning target |
|---|---:|
| Registered identities | At least 30-50 real students |
| Independent images per identity | At least 15-30 across sessions |
| Separate recording sessions | At least 3 sessions per identity |
| Cameras/devices | More than one when available |
| Lighting conditions | Normal, low, bright, and mixed lighting |
| Poses | Front, left, right, up, and down |
| Unknown-person holdout identities | Separate identities not used during training |
| Session holdout | Data from unseen sessions |

Minimum targets are planning thresholds, not a guarantee of acceptable accuracy.

---

## Dataset Partitioning

Do not split individual face embeddings randomly across training and testing.

Use **person-disjoint partitioning**:

- Training identities.
- Validation identities.
- Test identities.
- Unknown-person identities.

```mermaid
sequenceDiagram
    participant D as Dataset
    participant T as Training identities
    participant V as Validation identities
    participant P as Person holdout
    participant U as Unknown identities

    D->>T: Enrollment identities for model updates
    D->>V: Threshold and hyperparameter tuning
    D->>P: Independent unseen-session identities
    D->>U: Genuine/open-set impostor identities
    T->>T: Train embedding model
    V->>V: Tune threshold
    P->>P: Measure recognition
    U->>U: Measure false acceptance
```

No identity used for test or unknown-person evaluation should be used for fine-tuning or threshold tuning.

---

## Future Training Pipeline

```mermaid
flowchart LR
    A[Approved raw face images] --> B[Face detection]
    B --> C[Quality validation]
    C --> D[Facenet512 feature extraction]
    D --> E[Person-disjoint train/validation split]
    E --> F[Metric-learning fine-tuning]
    F --> G[Validate threshold and EER]
    G --> H[Unseen-person and unknown-person test]
    H --> I{Release gates pass?}
    I -->|Yes| J[Versioned fine-tuned model]
    I -->|No| K[Keep pretrained model]
    J --> L[Canary deployment]
    L --> M[Monitor real attendance]
```

### 5-fold role

Person-level 5-fold cross-validation should evaluate the fine-tuning process.

In each outer fold:

1. Hold out people and sessions.
2. Fine-tune only on training identities.
3. Calibrate thresholds on validation identities.
4. Evaluate unseen identities and unknown persons.
5. Report mean and standard deviation for each metric.

The same 5-fold output should include:

- Accuracy
- Precision
- Recall
- F1-score
- FAR
- FRR
- ROC-AUC
- EER
- Confidence intervals
- Per-session and per-camera results

---

## Implementation Components

Future code additions should include:

```text
backend/
  training/
    dataset_loader.py
    split_person_disjoint.py
    triplet_dataset.py
    fine_tune_facenet512.py
    evaluate_model.py
    export_model.py
  artifacts/
    facenet512-finetuned-v1/
      model.weights
      model_metadata.json
      threshold.json
      training_report.json
```

Recommended configuration fields:

```json
{
  "base_model": "Facenet512",
  "base_weights": "pretrained",
  "fine_tuning": true,
  "loss": "supervised_contrastive",
  "training_epochs": 0,
  "learning_rate": 0.0,
  "threshold": 0.0,
  "cv_folds": 5,
  "approved_by": "",
  "dataset_version": "",
  "model_version": ""
}
```

The placeholder values must be replaced with measured values only after real training is conducted.

---

## Deployment and Rollback

The fine-tuned model must be versioned and deployed without overwriting the pretrained model.

```mermaid
stateDiagram-v2
    [*] --> Pretrained
    Pretrained --> CandidateTraining
    CandidateTraining --> OfflineEvaluation
    OfflineEvaluation --> Rejected: gates fail
    Rejected --> Pretrained
    OfflineEvaluation --> Canary: gates pass
    Canary --> Production: monitored metrics pass
    Canary --> Pretrained: regression detected
    Production --> Pretrained: operator rollback
```

Deployment rules:

1. Keep pretrained Facenet512 as the default fallback.
2. Store model weights outside source control.
3. Verify model hash and metadata at startup.
4. Start with canary attendance only.
5. Compare false acceptance and false rejection against the baseline.
6. Preserve a one-command rollback.
7. Never automatically use synthetic data for model weights or production thresholds.

---

## Release Gates

Fine-tuning must not be deployed unless all practical gates pass.

| Gate | Proposed requirement |
|---|---|
| Real identities | Approved real-person dataset |
| Independent test identities | Not used during training or threshold tuning |
| Accuracy | Predefined target and confidence interval |
| Precision | Predefined target and confidence interval |
| FAR | Below institution-approved operational limit |
| FRR | Below institution-approved operational limit |
| EER | No worse than production baseline |
| Unknown rejection | Verified against non-enrolled identities |
| Cross-session stability | Unseen-session test passes |
| Privacy | Consent, retention, access, and deletion requirements verified |
| Rollback | Pretrained model can be restored |

Targets should be approved by the project supervisor or institution, not selected after seeing the result.

---

## Privacy and Governance

Fine-tuning handles biometric information and requires stronger controls.

- Obtain informed consent.
- Document purpose and retention period.
- Restrict raw image access.
- Prefer encrypted or access-controlled storage.
- Avoid embedding exports in reports.
- Support subject deletion and profile removal.
- Record model/dataset versions and approval history.
- Prevent unknown users from supplying training data.
- Audit each enrollment and model update.

---

## Risks

| Risk | Mitigation |
|---|---|
| Small-dataset overfitting | More identities, person-disjoint holdout |
| Pose/environment memorisation | Multiple sessions and devices |
| Unknown-person false acceptance | Separate impostor and open-set evaluation |
| Embedding distribution drift | Canary, monitoring, retraining trigger |
| Privacy incident | Least-privilege storage, deletion, audit |
| Accuracy regression | Versioned rollback |
| Synthetic data bias | Exclude synthetic identities from production training |

---

## Implementation Status

The following is not currently implemented:

- Neural-network fine-tuning.
- Facenet512 weight updates.
- A fine-tuned model export.
- Automatic synthetic-data exclusion from a training job.
- A production model registry.
- Canary deployment.
- Biometric consent workflow.

The following is currently implemented:

- Per-student mean-centroid construction.
- Person-level 5-fold recognition evaluation.
- Cosine-threshold calibration.
- `backend/trained_recognition_model.json` artifact generation.
- Runtime loading of centroids and calibrated threshold.

---

## Decision

Fine-tuning should remain deferred until real, diverse, consented and independent student data is available. Until then, the safer system is the pretrained Facenet512 embedding model combined with per-student centroid training and 5-fold threshold calibration.
