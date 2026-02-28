"""Routing accuracy metrics: precision, recall, F1 per class."""

from __future__ import annotations

from collections import Counter
from typing import Any


def compute_routing_metrics(predictions: list[str], ground_truth: list[str]) -> dict[str, Any]:
    """Compute routing classification metrics.

    Args:
        predictions: list of predicted routes ("sql", "vector", "hybrid")
        ground_truth: list of expected routes

    Returns:
        Dict with per-class and macro metrics.
    """
    classes = sorted(set(ground_truth) | set(predictions))

    per_class: dict[str, dict[str, float]] = {}
    confusion: dict[str, Counter] = {c: Counter() for c in classes}

    for pred, true in zip(predictions, ground_truth, strict=True):
        confusion[true][pred] += 1

    for cls in classes:
        tp = confusion[cls][cls]
        fp = sum(confusion[other][cls] for other in classes if other != cls)
        fn = sum(confusion[cls][other] for other in classes if other != cls)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        per_class[cls] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": sum(confusion[cls].values()),
        }

    # Macro averages
    macro_p = sum(m["precision"] for m in per_class.values()) / len(classes) if classes else 0
    macro_r = sum(m["recall"] for m in per_class.values()) / len(classes) if classes else 0
    macro_f1 = sum(m["f1"] for m in per_class.values()) / len(classes) if classes else 0

    accuracy = (
        sum(1 for p, t in zip(predictions, ground_truth, strict=True) if p == t) / len(ground_truth)
        if ground_truth
        else 0.0
    )

    # Confusion matrix
    matrix = {true_cls: dict(confusion[true_cls]) for true_cls in classes}

    return {
        "accuracy": round(accuracy, 4),
        "macro_precision": round(macro_p, 4),
        "macro_recall": round(macro_r, 4),
        "macro_f1": round(macro_f1, 4),
        "per_class": per_class,
        "confusion_matrix": matrix,
        "num_examples": len(ground_truth),
    }
