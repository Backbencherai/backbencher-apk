"""Exact SHAP values for small regression trees, in place of the shap package."""
from __future__ import annotations

from itertools import combinations
from math import factorial

import numpy as np


def _tree(t, x: np.ndarray, out: np.ndarray, scale: float) -> None:
    feats = sorted({int(f) for f in t.feature if f >= 0})

    def value(known: frozenset, node: int = 0) -> float:
        """Expected output when only the `known` features are given; others follow the training sample."""
        a, b, f = t.children_left[node], t.children_right[node], t.feature[node]
        if a < 0:
            return float(t.value[node, 0, 0])
        if f in known:
            return value(known, a if np.float32(x[f]) <= t.threshold[node] else b)
        n = t.weighted_n_node_samples
        return (n[a] * value(known, a) + n[b] * value(known, b)) / n[node]
    m = len(feats)
    v = {frozenset(c): value(frozenset(c)) for k in range(m + 1) for c in combinations(feats, k)}
    for f in feats:
        for s, base in v.items():
            if f not in s:
                out[f] += scale * factorial(len(s)) * factorial(m - len(s) - 1) / factorial(m) * (v[s | {f}] - base)


def shap_values(model, x: np.ndarray) -> np.ndarray:
    """For a fitted GradientBoostingRegressor with shallow trees and one row of features."""
    out = np.zeros(len(x))
    for e in model.estimators_.ravel():
        _tree(e.tree_, x, out, model.learning_rate)
    return out
