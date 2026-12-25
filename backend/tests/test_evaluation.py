import unittest

import numpy as np

from evaluation import (
    cosine_distance,
    create_synthetic_students,
    evaluate_five_fold,
)


class EvaluationTests(unittest.TestCase):
    def test_cosine_distance_is_range_bounded(self):
        self.assertAlmostEqual(cosine_distance([1, 0], [1, 0]), 0.0)
        distance = cosine_distance([1, 0], [0, 1])
        self.assertGreater(distance, 0.99)

    def test_five_fold_synthetic_evaluation(self):
        students = {
            "student-a": [[1.0, 0.05 + index * 0.01] for index in range(5)],
            "student-b": [[-1.0, 0.05 + index * 0.01] for index in range(5)],
        }
        folds, summary, _, pooled = evaluate_five_fold(students)

        self.assertEqual(len(folds), 5)
        self.assertEqual(summary.student_count, 2)
        self.assertEqual(summary.fold_count, 5)
        self.assertGreaterEqual(summary.mean_accuracy, 0.0)
        self.assertLessEqual(summary.mean_accuracy, 1.0)
        self.assertIn("distances", pooled)
        self.assertIn("labels", pooled)

    def test_five_fold_rejects_too_few_students_or_samples(self):
        with self.assertRaises(ValueError):
            evaluate_five_fold({"only": [[1.0] for _ in range(5)]})
        with self.assertRaises(ValueError):
            evaluate_five_fold(
                {
                    "a": [[1.0] for _ in range(4)],
                    "b": [[-1.0] for _ in range(5)],
                }
            )

    def test_synthetic_bootstrap_creates_34_students(self):
        source = {
            "a": [[1.0, 0.0] for _ in range(5)],
            "b": [[-1.0, 0.0] for _ in range(5)],
        }
        synthetic = create_synthetic_students(source, 34, 5, 0.02, 2026)
        self.assertEqual(len(synthetic), 34)
        self.assertTrue(all(len(samples) == 5 for samples in synthetic.values()))


if __name__ == "__main__":
    unittest.main()
