"""Export the original Joblib models in their scikit-learn 1.9.1 environment."""
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, VotingRegressor

NODE_DTYPE = np.dtype([
    ("left", "<i8"), ("right", "<i8"), ("feature", "<i8"), ("threshold", "<f8"),
    ("value", "<f8"), ("missing_left", "?"),
])


def pack_trees(trees):
    nodes = []
    roots = []
    offset = 0
    for left, right, feature, threshold, value, missing_left, is_leaf in trees:
        roots.append(offset)
        nodes.append(np.rec.fromarrays([
            np.where(is_leaf, -1, left.astype("<i8") + offset),
            np.where(is_leaf, -1, right.astype("<i8") + offset),
            feature, threshold, value, missing_left,
        ], dtype=NODE_DTYPE))
        offset += len(left)
    return np.concatenate(nodes), np.array(roots, dtype="<i8")


def export_models(assets):
    paths = []
    for version in ("v4", "v5", "v6"):
        source = joblib.load(assets / f"{version}.joblib")
        model = source["estimator"] if version == "v4" else source["model"] if version == "v6" else source
        forest, boosted = model.estimators_
        if (not isinstance(model, VotingRegressor) or
                not isinstance(forest, ExtraTreesRegressor) or
                not isinstance(boosted, HistGradientBoostingRegressor)):
            raise ValueError(f"{version}: unexpected estimator families")
        forest_nodes, forest_roots = pack_trees(
            (t.children_left, t.children_right, t.feature, t.threshold, t.value[:, 0, 0],
             t.missing_go_to_left, t.children_left < 0)
            for t in (estimator.tree_ for estimator in forest.estimators_)
        )
        if any(len(iteration) != 1 for iteration in boosted._predictors):
            raise ValueError(f"{version}: expected one boosting tree per iteration")
        nodes = [iteration[0].nodes for iteration in boosted._predictors]
        if any(tree["is_categorical"].any() for tree in nodes):
            raise ValueError(f"{version}: categorical tree splits are unsupported")
        boost_nodes, boost_roots = pack_trees(
            tuple(tree[field] for field in ("left", "right", "feature_idx", "num_threshold",
                                           "value", "missing_go_to_left", "is_leaf"))
            for tree in nodes
        )
        metadata = {"features": np.asarray(source["features"], dtype=str)} if version == "v4" else {}
        path = assets / f"{version}.npz"
        np.savez_compressed(path, forest=forest_nodes, forest_roots=forest_roots,
                            boosted=boost_nodes, boosted_roots=boost_roots,
                            baseline=boosted._baseline_prediction, weights=np.asarray(model.weights),
                            **metadata)
        paths.append(path)
    return paths


if __name__ == "__main__":
    assets = Path(__file__).resolve().parents[1] / "assets"
    manifest = assets / "manifest.json"
    index = json.loads(manifest.read_bytes())
    for path in export_models(assets):
        index["files_sha256"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
