"""Predict with the published numeric tree arrays on the supported Python versions."""
import numpy as np


def sum_trees(samples, nodes, roots, baseline):
    total = np.full(len(samples), baseline, dtype=np.float64)
    for root in roots:
        positions = np.full(len(samples), root, dtype=np.intp)
        active = np.flatnonzero(nodes["left"][positions] >= 0)
        while active.size:
            current = nodes[positions[active]]
            value = samples[active, current["feature"]]
            go_left = np.where(np.isnan(value), current["missing_left"], value <= current["threshold"])
            positions[active] = np.where(go_left, current["left"], current["right"])
            active = active[nodes["left"][positions[active]] >= 0]
        total += nodes["value"][positions]
    return total


def predict(model, samples):
    # ExtraTrees compares float32-rounded inputs to float64 thresholds.
    forest = sum_trees(samples.astype(np.float32), model["forest"], model["forest_roots"], 0.0)
    boosted = sum_trees(samples, model["boosted"], model["boosted_roots"], model["baseline"].item())
    return np.average([forest / len(model["forest_roots"]), boosted], axis=0, weights=model["weights"])
