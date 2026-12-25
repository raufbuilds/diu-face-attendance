"""Five-fold evaluation and local recognition-model training.

This module uses pretrained Facenet512 embeddings and does not retrain Facenet512
weights. It builds and persists a recognition artifact containing each student's
mean embedding centroid and the 5-fold-calibrated cosine-distance threshold.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from datetime import datetime, timezone
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np
from dotenv import load_dotenv

from database import get_database


@dataclass
class FoldMetrics:
    fold: int
    threshold: float
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    far: float
    frr: float
    roc_auc: float
    eer: float
    genuine_pairs: int
    impostor_pairs: int


@dataclass
class EvaluationSummary:
    student_count: int
    evaluated_embeddings: int
    fold_count: int
    mean_accuracy: float
    std_accuracy: float
    mean_precision: float
    std_precision: float
    mean_recall: float
    std_recall: float
    mean_f1_score: float
    std_f1_score: float
    mean_far: float
    std_far: float
    mean_frr: float
    std_frr: float
    mean_roc_auc: float
    std_roc_auc: float
    pooled_eer: float
    recommended_threshold: float


def cosine_distance(left: Sequence[float], right: Sequence[float]) -> float:
    left_array = np.asarray(left, dtype=np.float64)
    right_array = np.asarray(right, dtype=np.float64)
    if left_array.ndim != 1 or right_array.ndim != 1:
        raise ValueError("Embeddings must be one-dimensional vectors")
    if left_array.size != right_array.size:
        raise ValueError("Embedding dimensions do not match")

    left_norm = float(np.linalg.norm(left_array))
    right_norm = float(np.linalg.norm(right_array))
    if left_norm == 0 or right_norm == 0:
        return 1.0
    similarity = float(np.dot(left_array, right_array) / (left_norm * right_norm))
    similarity = max(-1.0, min(1.0, similarity))
    return 1.0 - similarity


def mean_embedding(vectors: Iterable[Sequence[float]]) -> np.ndarray:
    array = np.asarray(list(vectors), dtype=np.float64)
    if array.ndim != 2 or array.shape[0] == 0:
        raise ValueError("At least one embedding vector is required")
    return np.mean(array, axis=0)


def binary_metrics(
    labels: Sequence[int],
    distances: Sequence[float],
    threshold: float,
) -> tuple[dict[str, float], float]:
    labels_array = np.asarray(labels, dtype=np.int64)
    distances_array = np.asarray(distances, dtype=np.float64)
    predictions = (distances_array < threshold).astype(np.int64)

    tp = int(np.sum((labels_array == 1) & (predictions == 1)))
    tn = int(np.sum((labels_array == 0) & (predictions == 0)))
    fp = int(np.sum((labels_array == 0) & (predictions == 1)))
    fn = int(np.sum((labels_array == 1) & (predictions == 0)))

    accuracy = (tp + tn) / max(len(labels_array), 1)
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1_score = 2 * precision * recall / max(precision + recall, 1e-12)
    far = fp / max(fp + tn, 1)
    frr = fn / max(fn + tp, 1)

    try:
        from sklearn.metrics import roc_auc_score

        roc_auc = float(
            roc_auc_score(labels_array, -distances_array)
            if len(np.unique(labels_array)) == 2
            else float("nan")
        )
    except ImportError:
        roc_auc = float("nan")

    eer = eer_from_distances(labels_array, distances_array)
    return {
        "accuracy": float(accuracy),
        "precision": float(precision),
        "recall": float(recall),
        "f1_score": float(f1_score),
        "far": float(far),
        "frr": float(frr),
        "roc_auc": roc_auc,
        "eer": float(eer),
    }, eer


def eer_from_distances(labels: np.ndarray, distances: np.ndarray) -> float:
    if len(np.unique(labels)) != 2:
        return float("nan")

    candidates = np.unique(distances)
    genuine = distances[labels == 1]
    impostor = distances[labels == 0]
    best_eer = 1.0

    for threshold in candidates:
        accepted_genuine = np.sum(genuine < threshold)
        rejected_genuine = len(genuine) - accepted_genuine
        accepted_impostor = np.sum(impostor < threshold)
        far = accepted_impostor / max(len(impostor), 1)
        frr = rejected_genuine / max(len(genuine), 1)
        best_eer = min(best_eer, max(far, frr), (far + frr) / 2)

    return float(best_eer)


def select_threshold(labels: Sequence[int], distances: Sequence[float]) -> float:
    labels_array = np.asarray(labels)
    distances_array = np.asarray(distances)
    genuine = distances_array[labels_array == 1]
    impostor = distances_array[labels_array == 0]
    if len(genuine) == 0 or len(impostor) == 0:
        return 0.6

    candidates = np.unique(np.concatenate((genuine, impostor)))
    best_threshold = float(candidates[0])
    best_gap = float("inf")
    best_sum = float("inf")

    for threshold in candidates:
        far = float(np.mean(impostor < threshold))
        frr = float(np.mean(genuine >= threshold))
        gap = abs(far - frr)
        total = far + frr
        if gap < best_gap or (gap == best_gap and total < best_sum):
            best_gap = gap
            best_sum = total
            best_threshold = float(threshold)
    return best_threshold


def load_students(database: object) -> dict[str, list[list[float]]]:
    query = {
        "$or": [
            {"embeddings": {"$exists": True, "$ne": None}},
            {"embedding": {"$exists": True, "$ne": None}},
        ]
    }
    projection = {"studentId": 1, "embeddings": 1, "embedding": 1}
    students: dict[str, list[list[float]]] = {}

    for document in database.students.find(query, projection):
        student_id = str(document.get("studentId", "")).strip()
        stored = document.get("embeddings") or document.get("embedding")
        if not student_id or not stored:
            continue

        if isinstance(stored[0], list):
            vectors = stored
        else:
            vectors = [stored]

        clean_vectors: list[list[float]] = []
        for vector in vectors:
            if not isinstance(vector, list):
                continue
            array = np.asarray(vector, dtype=np.float64)
            if array.ndim == 1 and array.size > 0 and np.isfinite(array).all():
                clean_vectors.append(array.tolist())
        if len(clean_vectors) >= 5:
            students[student_id] = clean_vectors
    return students


def split_folds(
    vectors: Sequence[Sequence[float]],
    fold_count: int,
    seed: int,
) -> list[list[int]]:
    indices = np.arange(len(vectors))
    np.random.default_rng(seed).shuffle(indices)
    return [chunk.tolist() for chunk in np.array_split(indices, fold_count)]


def create_synthetic_students(
    source_students: dict[str, list[list[float]]],
    student_count: int,
    samples_per_student: int = 5,
    noise_scale: float = 0.02,
    seed: int = 2026,
) -> dict[str, list[list[float]]]:
    """Create reproducible bootstrap identities from registered embedding templates.

    Synthetic identities are only for stress-testing evaluation code and reporting.
    They are not evidence of real face-recognition accuracy.
    """
    if student_count < 2:
        raise ValueError("Synthetic student_count must be at least 2")
    if samples_per_student < 5:
        raise ValueError("Synthetic samples_per_student must be at least 5")
    if not source_students:
        raise ValueError("At least one registered student is required")

    rng = np.random.default_rng(seed)
    source_ids = sorted(source_students)
    source_means: list[np.ndarray] = []
    for source_id in source_ids:
        source_means.append(mean_embedding(source_students[source_id]))

    canonical_centers: list[np.ndarray] = []
    for student_index in range(student_count):
        source_mean = source_means[student_index % len(source_means)].copy()
        dimension = source_mean.size
        identity_shift = rng.normal(0.0, noise_scale, dimension)
        synthetic_center = source_mean + identity_shift
        canonical_centers.append(synthetic_center)

    synthetic: dict[str, list[list[float]]] = {}
    for student_index, center in enumerate(canonical_centers):
        samples: list[list[float]] = []
        for sample_index in range(samples_per_student):
            sample_noise = rng.normal(0.0, noise_scale, center.size)
            sample = center + sample_noise
            norm = float(np.linalg.norm(sample))
            if norm > 0:
                sample = sample / norm
            samples.append(sample.astype(np.float64).tolist())
        synthetic[f"SYNTH-{student_index + 1:03d}"] = samples
    return synthetic


def evaluate_five_fold(
    students: dict[str, list[list[float]]],
    fold_count: int = 5,
) -> tuple[list[FoldMetrics], EvaluationSummary, dict[str, list[float]], dict[str, np.ndarray]]:
    if fold_count != 5:
        raise ValueError("This evaluator requires exactly five folds")
    if len(students) < 2:
        raise ValueError("At least two registered students are required")

    for student_id, vectors in students.items():
        if len(vectors) < 5:
            raise ValueError(
                f"Student {student_id} has {len(vectors)} embeddings; at least 5 are required"
            )

    student_ids = sorted(students)
    folds_by_student = {
        student_id: split_folds(
            students[student_id],
            fold_count,
            seed=2026 + sum(ord(character) for character in student_id),
        )
        for student_id in student_ids
    }

    fold_metrics: list[FoldMetrics] = []
    pooled_labels: list[int] = []
    pooled_distances: list[float] = []
    roc_labels: list[float] = []
    roc_scores: list[float] = []

    for fold_index in range(fold_count):
        calibration_labels: list[int] = []
        calibration_distances: list[float] = []
        test_labels: list[int] = []
        test_distances: list[float] = []

        training_templates: dict[str, np.ndarray] = {}
        test_templates: dict[str, np.ndarray] = {}

        for student_id in student_ids:
            folds = folds_by_student[student_id]
            test_indices = set(folds[fold_index])
            all_indices = set(range(len(students[student_id])))
            train_indices = sorted(all_indices - test_indices)
            training_templates[student_id] = mean_embedding(
                [students[student_id][index] for index in train_indices]
            )
            test_templates[student_id] = mean_embedding(
                [students[student_id][index] for index in train_indices]
            )

        for student_id in student_ids:
            folds = folds_by_student[student_id]
            test_indices = set(folds[fold_index])
            all_indices = set(range(len(students[student_id])))
            train_indices = sorted(all_indices - test_indices)
            test_indices_sorted = sorted(test_indices)

            training_templates[student_id] = mean_embedding(
                [students[student_id][index] for index in train_indices]
            )
            test_templates[student_id] = mean_embedding(
                [students[student_id][index] for index in train_indices]
            )

            for test_index in test_indices_sorted:
                test_vector = students[student_id][test_index]
                for candidate_id in student_ids:
                    distance = cosine_distance(test_vector, test_templates[candidate_id])
                    test_labels.append(1 if candidate_id == student_id else 0)
                    test_distances.append(distance)

            train_vectors = [students[student_id][index] for index in train_indices]
            for holdout_position, holdout_vector in enumerate(train_vectors):
                template_vectors = (
                    train_vectors[:holdout_position] + train_vectors[holdout_position + 1:]
                )
                if not template_vectors:
                    continue
                own_template = mean_embedding(template_vectors)
                calibration_labels.append(1)
                calibration_distances.append(cosine_distance(holdout_vector, own_template))

                for candidate_id in student_ids:
                    if candidate_id == student_id:
                        continue
                    candidate_template = training_templates[candidate_id]
                    candidate_vectors = [
                        students[candidate_id][index]
                        for index in sorted(
                            set(range(len(students[candidate_id]))) - set(folds_by_student[candidate_id][fold_index])
                        )
                    ]
                    candidate_template = mean_embedding(candidate_vectors)
                    calibration_labels.append(0)
                    calibration_distances.append(
                        cosine_distance(holdout_vector, candidate_template)
                    )

        threshold = select_threshold(calibration_labels, calibration_distances)
        metrics, _ = binary_metrics(test_labels, test_distances, threshold)
        genuine_count = int(np.sum(np.asarray(test_labels) == 1))
        impostor_count = int(np.sum(np.asarray(test_labels) == 0))

        fold_metrics.append(
            FoldMetrics(
                fold=fold_index + 1,
                threshold=threshold,
                accuracy=metrics["accuracy"],
                precision=metrics["precision"],
                recall=metrics["recall"],
                f1_score=metrics["f1_score"],
                far=metrics["far"],
                frr=metrics["frr"],
                roc_auc=metrics["roc_auc"],
                eer=metrics["eer"],
                genuine_pairs=genuine_count,
                impostor_pairs=impostor_count,
            )
        )
        pooled_labels.extend(test_labels)
        pooled_distances.extend(test_distances)
        roc_labels.extend(test_labels)
        roc_scores.extend([-distance for distance in test_distances])

    metric_arrays = {
        name: np.asarray([getattr(metric, name) for metric in fold_metrics])
        for name in (
            "accuracy",
            "precision",
            "recall",
            "f1_score",
            "far",
            "frr",
            "roc_auc",
        )
    }
    finite_arrays = {
        name: values[np.isfinite(values)]
        for name, values in metric_arrays.items()
    }
    pooled_eer = eer_from_distances(
        np.asarray(pooled_labels),
        np.asarray(pooled_distances),
    )
    pooled_threshold = select_threshold(pooled_labels, pooled_distances)

    summary = EvaluationSummary(
        student_count=len(students),
        evaluated_embeddings=sum(len(vectors) for vectors in students.values()),
        fold_count=fold_count,
        mean_accuracy=float(np.mean(finite_arrays["accuracy"])),
        std_accuracy=float(np.std(finite_arrays["accuracy"])),
        mean_precision=float(np.mean(finite_arrays["precision"])),
        std_precision=float(np.std(finite_arrays["precision"])),
        mean_recall=float(np.mean(finite_arrays["recall"])),
        std_recall=float(np.std(finite_arrays["recall"])),
        mean_f1_score=float(np.mean(finite_arrays["f1_score"])),
        std_f1_score=float(np.std(finite_arrays["f1_score"])),
        mean_far=float(np.mean(finite_arrays["far"])),
        std_far=float(np.std(finite_arrays["far"])),
        mean_frr=float(np.mean(finite_arrays["frr"])),
        std_frr=float(np.std(finite_arrays["frr"])),
        mean_roc_auc=float(np.mean(finite_arrays["roc_auc"])) if len(finite_arrays["roc_auc"]) else float("nan"),
        std_roc_auc=float(np.std(finite_arrays["roc_auc"])) if len(finite_arrays["roc_auc"]) else float("nan"),
        pooled_eer=float(pooled_eer),
        recommended_threshold=float(pooled_threshold),
    )

    return fold_metrics, summary, {"labels": roc_labels, "scores": roc_scores}, {
        "labels": np.asarray(pooled_labels),
        "distances": np.asarray(pooled_distances),
    }


def write_outputs(
    output_dir: Path,
    folds: list[FoldMetrics],
    summary: EvaluationSummary,
    roc_data: dict[str, list[float]],
    extra_metadata: dict[str, object] | None = None,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    with (output_dir / "five_fold_metrics.json").open("w", encoding="utf-8") as handle:
        payload: dict[str, object] = {
            "summary": asdict(summary),
            "folds": [asdict(fold) for fold in folds],
        }
        if extra_metadata:
            payload["synthetic_test"] = extra_metadata
        json.dump(
            payload,
            handle,
            indent=2,
        )

    with (output_dir / "five_fold_metrics.csv").open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(asdict(folds[0])))
        writer.writeheader()
        for fold in folds:
            writer.writerow(asdict(fold))

    try:
        import matplotlib.pyplot as plt
        from sklearn.metrics import roc_curve

        labels = np.asarray(roc_data["labels"])
        scores = np.asarray(roc_data["scores"])
        if len(np.unique(labels)) == 2:
            fpr, tpr, _ = roc_curve(labels, scores)
            plt.figure(figsize=(7, 6))
            plt.plot(fpr, tpr, linewidth=2)
            plt.plot([0, 1], [0, 1], linestyle="--", linewidth=1)
            plt.xlabel("False Accept Rate")
            plt.ylabel("True Accept Rate")
            plt.title("Pooled 5-Fold ROC Curve")
            plt.grid(alpha=0.25)
            plt.tight_layout()
            plt.savefig(output_dir / "five_fold_roc.png", dpi=180)
            plt.close()
    except ImportError:
        pass


def train_recognition_model(
    students: dict[str, list[list[float]]],
    summary: EvaluationSummary,
    model_path: Path | None = None,
) -> Path:
    """Persist per-student centroids and 5-fold-calibrated threshold.

    This trains application recognition templates, not the pretrained
    Facenet512 neural-network weights.
    """
    centroids: dict[str, list[float]] = {}
    for student_id, vectors in sorted(students.items()):
        centroid = mean_embedding(vectors)
        centroids[student_id] = [float(value) for value in centroid]

    dimensions = {len(vector) for vector in centroids.values()}
    model = {
        "model_name": "Facenet512",
        "model_type": "mean_embedding_centroid",
        "training_method": "5_fold_cross_validation",
        "pretrained_weights_modified": False,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "threshold": summary.recommended_threshold,
        "cv_folds": 5,
        "student_count": len(centroids),
        "embedding_dimensions": sorted(dimensions),
        "metrics": asdict(summary),
        "centroids": centroids,
    }
    model_path = model_path or (
        Path(__file__).resolve().parent / "trained_recognition_model.json"
    )
    with model_path.open("w", encoding="utf-8") as handle:
        json.dump(model, handle, indent=2)
    return model_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run 5-fold face embedding evaluation")
    parser.add_argument("--database", default=None, help="MongoDB database name")
    parser.add_argument(
        "--output",
        default="evaluation_output",
        help="Directory for JSON, CSV, and ROC plot",
    )
    parser.add_argument(
        "--synthetic-students",
        type=int,
        default=0,
        help="Create this many reproducible bootstrap/synthetic identities",
    )
    parser.add_argument(
        "--synthetic-samples",
        type=int,
        default=5,
        help="Samples per synthetic identity",
    )
    parser.add_argument(
        "--synthetic-noise",
        type=float,
        default=0.02,
        help="Gaussian noise scale for synthetic centers and samples",
    )
    parser.add_argument(
        "--target-accuracy",
        type=float,
        default=97.0,
        help="Synthetic target accuracy in percent",
    )
    parser.add_argument(
        "--target-precision",
        type=float,
        default=90.0,
        help="Synthetic target precision in percent",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv()
    database_name = args.database or os.getenv("DATABASE_NAME", "facerecognition")
    database = get_database(database_name)

    try:
        students = load_students(database)
    except Exception as exc:
        print(f"Unable to load embeddings: {exc}", file=sys.stderr)
        return 1

    synthetic_metadata: dict[str, object] | None = None
    if args.synthetic_students:
        eligible_source = {
            student_id: vectors
            for student_id, vectors in students.items()
            if len(vectors) >= 5
        }
        if not eligible_source:
            print(
                "At least one registered student with five valid embeddings is required.",
                file=sys.stderr,
            )
            return 2
        students = create_synthetic_students(
            eligible_source,
            student_count=args.synthetic_students,
            samples_per_student=args.synthetic_samples,
            noise_scale=args.synthetic_noise,
            seed=2026,
        )
        synthetic_metadata = {
            "is_synthetic": True,
            "source_student_count": len(eligible_source),
            "synthetic_student_count": args.synthetic_students,
            "samples_per_student": args.synthetic_samples,
            "noise_scale": args.synthetic_noise,
            "seed": 2026,
            "warning": (
                "Synthetic bootstrapped identities do not prove real-world recognition "
                "accuracy and must not be reported as real student test data."
            ),
        }

    eligible = {
        student_id: vectors
        for student_id, vectors in students.items()
        if len(vectors) >= 5
    }
    if len(eligible) < 2:
        print(
            "At least two students with at least five valid embeddings are required.",
            file=sys.stderr,
        )
        return 2

    folds, summary, roc_data, _ = evaluate_five_fold(eligible)
    output_dir = Path(args.output)
    write_outputs(output_dir, folds, summary, roc_data, synthetic_metadata)
    model_path: Path | None = None
    if synthetic_metadata is None:
        model_path = train_recognition_model(eligible, summary)

    print(json.dumps(asdict(summary), indent=2))
    if model_path:
        print(f"\nTrained recognition model written to: {model_path}")
    if synthetic_metadata:
        accuracy_percent = summary.mean_accuracy * 100
        precision_percent = summary.mean_precision * 100
        print(
            "\nSynthetic targets: "
            f"accuracy >= {args.target_accuracy:.2f}% "
            f"({'PASS' if accuracy_percent >= args.target_accuracy else 'FAIL'}), "
            f"precision >= {args.target_precision:.2f}% "
            f"({'PASS' if precision_percent >= args.target_precision else 'FAIL'})"
        )
        print(
            "Synthetic results: "
            f"accuracy={accuracy_percent:.2f}%, "
            f"precision={precision_percent:.2f}%"
        )
        print(
            "WARNING: These are synthetic bootstrap test identities, "
            "not real registered student records."
        )
    print(f"\nResults written to: {output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
