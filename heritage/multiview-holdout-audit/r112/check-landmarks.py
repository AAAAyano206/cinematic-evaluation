"""Check R111 G image landmarks against the fixed R110 camera matrices on CPU."""

import argparse
from hashlib import sha256
import json
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

FRAME_SIZE = (1536, 1024)
PLATE_SIZE = (1152, 768)
LEFT_VIEWS = (2, 3, 4)
FRAMES = (
    "stage/take/c01.png",
    "stage/take/d02.png",
    "stage/take/c03.png",
    "joint/g04.png",
    "stage/take/c05.png",
    "stage/take/e06.png",
)
CONTACT_FIELDS = {"ground", "mirror"}
SAMPLES = 500


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_frames(stage):
    expected = json.loads((stage / "joint/retake-check.json").read_text())["images"]
    frames = {}
    for index, relative in enumerate(FRAMES, start=1):
        path = stage / relative
        actual = digest(path)
        if actual != expected[path.name]:
            raise ValueError(f"R111 frame hash mismatch in view {index}")
        with Image.open(path) as image:
            if image.size != FRAME_SIZE:
                raise ValueError(f"R111 frame size mismatch in view {index}")
            image.load()
        frames[index] = {"file": relative, "sha256": actual, "size": FRAME_SIZE}
    return frames


def read_points(path):
    data = json.loads(path.read_text())
    if set(data) != {str(i) for i in range(1, 7)}:
        raise ValueError("Expected point inventories for views 1–6")
    for view in data.values():
        for name, coordinates in view.items():
            if (
                len(coordinates) != 2
                or any(
                    type(value) is not int or not 0 <= value < bound
                    for value, bound in zip(coordinates, FRAME_SIZE)
                )
            ):
                raise ValueError(f"Invalid pixel coordinates for {name}")
    return {int(index): view for index, view in data.items()}


def camera_matrices(geometry):
    scale = np.diag((*np.divide(FRAME_SIZE, PLATE_SIZE), 1))
    return {
        view["index"]: scale @ np.asarray(view["K"]) @ np.asarray(view["transform"])[:3]
        for view in geometry["views"]
    }


def predict(cameras, source_indices, target_index, a, b):
    matrix_a, matrix_b = [cameras[i] for i in source_indices]
    rows = np.stack(
        (
            a[..., 0, None] * matrix_a[2] - matrix_a[0],
            a[..., 1, None] * matrix_a[2] - matrix_a[1],
            b[..., 0, None] * matrix_b[2] - matrix_b[0],
            b[..., 1, None] * matrix_b[2] - matrix_b[1],
        ),
        axis=-2,
    )
    homogeneous = np.linalg.svd(rows)[2][..., -1, :]
    if np.any(np.isclose(homogeneous[..., 3], 0)):
        raise ValueError("Degenerate triangulation")
    world = homogeneous / homogeneous[..., 3, None]
    projection = world @ cameras[target_index].T
    if any(np.any((world @ cameras[i].T)[..., 2] <= 0) for i in (*source_indices, target_index)):
        raise ValueError("Triangulated point is behind a camera")
    return projection[..., :2] / projection[..., 2, None]


def held_view(cameras, points, target, rng):
    first, second = source = tuple(i for i in LEFT_VIEWS if i != target)
    rows = {}
    for name in sorted(set(points[first]) & set(points[second]) & set(points[target])):
        a, b, observed = map(np.asarray, (points[first][name], points[second][name], points[target][name]))
        predicted = predict(cameras, source, target, a, b)
        jitter = rng.uniform(-3, 3, (3, SAMPLES, 2))
        jittered_prediction = predict(cameras, source, target, a + jitter[0], b + jitter[1])
        jittered_error = np.linalg.norm(jittered_prediction - (observed + jitter[2]), axis=1)
        residual = predicted - observed
        rows[name] = {
            "kind": "view_dependent" if name.rsplit("_", 1)[-1] in CONTACT_FIELDS else "structure",
            "observed_px": observed.tolist(),
            "predicted_px": predicted.round(3).tolist(),
            "delta_px": residual.round(3).tolist(),
            "error_px": round(float(np.linalg.norm(residual)), 3),
            "jitter_p05_p95_px": np.percentile(jittered_error, (5, 95)).round(3).tolist(),
        }
    return {"source_views": source, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("main_checkout", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    start = perf_counter()
    research = args.main_checkout / "research"
    stage = research / "2026-12-28-parallax107"
    geometry_path = stage / "stage/plates/geometry.json"
    points_path = research / "2026-12-28-rig112/landmarks/points.json"
    frames = verify_frames(stage)
    geometry = json.loads(geometry_path.read_text())
    points = read_points(points_path)
    cameras = camera_matrices(geometry)
    scale = np.asarray(FRAME_SIZE) / PLATE_SIZE
    guides = {row["index"]: np.asarray(row["hubs"])[:2] * scale for row in geometry["views"]}
    controls = {}
    for target in LEFT_VIEWS:
        a, b = source = tuple(i for i in LEFT_VIEWS if i != target)
        predicted = predict(cameras, source, target, guides[a], guides[b])
        errors = np.linalg.norm(predicted - guides[target], axis=1)
        if errors.max() >= 0.01:
            raise ValueError("Geometry self-control exceeds 0.01 image pixels")
        controls[target] = errors.tolist()
    rng = np.random.default_rng(112)
    result = {
        "frame_size": FRAME_SIZE,
        "coordinate_units": "native_frame_px",
        "points_sha256": digest(points_path),
        "geometry_sha256": digest(geometry_path),
        "inputs": frames,
        "point_counts": {i: len(view) for i, view in points.items()},
        "control_expected_hubs_error_px": controls,
        "uniform_jitter_amplitude_px": 3,
        "jitter_trials_per_point": SAMPLES,
        "jitter_seed": 112,
        "excluded_views": {"1": "head-on, hubs occluded", "5": "rear-on, hubs occluded", "6": "no other right-side view"},
        "held_views": {i: held_view(cameras, points, i, rng) for i in LEFT_VIEWS},
        "elapsed_seconds": round(perf_counter() - start, 4),
        "python_version": sys.version.split()[0],
        "numpy_version": np.__version__,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
