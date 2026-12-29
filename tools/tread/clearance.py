"""Audit a 120 Hz world-space tread sample against the finite stage prism and road."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


WHEELS = ("FL", "FR", "RL", "RR")
FRAMES = 480
HZ = 120
EPS = 1e-6

# Rounded values as used by refit/shot/code/stage.py::barrier, in metres.
ORIGIN = np.array([63.913088, -.495379, 0.])
ANGLE = .7926187471506534
HALF_SPAN = .9811172
HEIGHT = .37731352
DEPTH = .46701759
BEVEL = .615
ALONG = np.array([np.cos(ANGLE), np.sin(ANGLE), 0.])
INWARD = np.array([ALONG[1], -ALONG[0], 0.])
UP = np.array([0., 0., 1.])
NORMALS = np.stack([-ALONG, ALONG, INWARD, BEVEL * UP - INWARD, -UP, UP])
NORMALS[3] /= np.sqrt(1 + BEVEL**2)
OFFSETS = np.array([HALF_SPAN, HALF_SPAN, DEPTH, 0., 0., HEIGHT])
FACE_NAMES = ("start", "end", "back", "bevel", "base", "top")


def faces(points):
    """The inward solid is the intersection of six closed half-spaces."""
    return (points - ORIGIN) @ NORMALS.T - OFFSETS


def swept_segments(previous, current):
    """Clip corresponding sample chords to the strictly interior prism."""
    previous = previous + EPS
    current = current + EPS
    slope = current - previous
    moving = np.abs(slope) > 1e-12
    roots = np.divide(-previous, slope, out=np.zeros_like(slope), where=moving)
    entry = np.maximum(0., np.where(slope < -1e-12, roots, -np.inf).max(axis=-1))
    exit_ = np.minimum(1., np.where(slope > 1e-12, roots, np.inf).min(axis=-1))
    checks = ~np.any(~moving & (previous >= 0.), axis=-1)
    return checks & (exit_ - entry > 1e-12)


def _indices(mask):
    return np.flatnonzero(mask).tolist()


def audit(world):
    """Measure point intersection, nearest exit depth and signed gap to z=0."""
    if (world.ndim != 4 or world.shape[:2] != (FRAMES, len(WHEELS))
            or world.shape[-1] != 3 or world.shape[-2] < 1):
        raise ValueError("world must have shape (480, 4, K, 3), with K >= 1")
    if world.dtype.kind not in "fiu" or not np.isfinite(world).all():
        raise ValueError("world must contain finite, real numeric coordinates in metres")

    samples = world.shape[2]
    ground = world[..., 2]
    gap = ground.min(axis=-1)
    below = (ground < -EPS).sum(axis=-1)
    inside_counts = np.zeros((FRAMES, 4), dtype=int)
    nearest = np.empty((FRAMES, 4))
    swept_counts = np.zeros((FRAMES - 1, 4), dtype=int)
    swept_only_counts = np.zeros_like(swept_counts)
    worst = [{"depth_m": 0., "frame": None, "point_index": None,
              "point_world_m": None, "nearest_face": None} for _ in WHEELS]
    previous = None

    for frame, points in enumerate(world):
        surface = faces(points)
        signed = surface.max(axis=-1)
        inside = signed < -EPS
        inside_counts[frame] = inside.sum(axis=-1)
        nearest[frame] = signed.min(axis=-1)
        if previous is not None:
            swept = swept_segments(previous, surface)
            swept_counts[frame - 1] = swept.sum(axis=-1)
            prior_inside = previous.max(axis=-1) < -EPS
            swept_only_counts[frame - 1] = (swept & ~prior_inside & ~inside).sum(axis=-1)
        previous = surface
        for wheel in np.flatnonzero(inside_counts[frame]):
            point = int(signed[wheel].argmin())
            depth = float(-signed[wheel, point])
            if depth > worst[wheel]["depth_m"]:
                face = int(surface[wheel, point].argmax())
                worst[wheel] = {
                    "depth_m": depth, "frame": frame, "point_index": point,
                    "point_world_m": points[wheel, point].tolist(),
                    "nearest_face": FACE_NAMES[face],
                }

    summaries = {}
    for wheel, name in enumerate(WHEELS):
        hits = inside_counts[:, wheel]
        count = int(hits.sum())
        gap_by_frame = gap[:, wheel]
        floor_frame = int(np.argmin(gap_by_frame))
        cross = swept_counts[:, wheel]
        sweep_only = swept_only_counts[:, wheel]
        summaries[name] = {
            "barrier_intersection_frames": _indices(hits > 0),
            "barrier_inside_point_samples": count,
            "barrier_peak_inside_points": int(hits.max()),
            "barrier_peak_inside_fraction": float(hits.max() / samples),
            "barrier_worst_penetration": worst[wheel],
            "barrier_swept_intervals_from_frame": _indices(cross > 0),
            "barrier_swept_points_total": int(cross.sum()),
            "barrier_swept_only_intervals_from_frame": _indices(sweep_only > 0),
            "barrier_swept_only_points_total": int(sweep_only.sum()),
            "road_min_signed_gap_m": float(gap_by_frame[floor_frame]),
            "road_min_gap_frame": floor_frame,
            "road_max_signed_gap_m": float(gap_by_frame.max()),
            "road_frames_with_tread_below_plane": int((below[:, wheel] > 0).sum()),
            "road_below_plane_point_samples": int(below[:, wheel].sum()),
        }

    return {
        "schema": "tread-clearance-v1",
        "frames": FRAMES, "sample_hz": HZ, "wheel_order": list(WHEELS),
        "samples_per_wheel_per_frame": samples, "tolerance_m": EPS,
        "geometry": {
            "road_z_m": 0., "barrier_origin_m": ORIGIN.tolist(), "barrier_angle_rad": ANGLE,
            "barrier_half_span_m": HALF_SPAN, "barrier_height_m": HEIGHT,
            "barrier_back_depth_m": DEPTH, "barrier_bevel_per_z": BEVEL,
        },
        "wheels": summaries,
        "any_wheel_barrier_intersection_frames": _indices(inside_counts.any(axis=1)),
        "any_wheel_barrier_swept_only_intervals_from_frame": _indices(swept_only_counts.any(axis=1)),
        "frame_wheel_series": {
            "road_min_signed_gap_m": gap.tolist(),
            "road_points_below": below.tolist(),
            "barrier_min_max_face_distance_m": nearest.tolist(),
            "barrier_inside_points": inside_counts.tolist(),
            "barrier_swept_points_from_frame": swept_counts.tolist(),
            "barrier_swept_only_points_from_frame": swept_only_counts.tolist(),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="NPZ containing world (480, 4, K, 3); FL FR RL RR")
    args = parser.parse_args()
    try:
        with np.load(args.path, allow_pickle=False) as archive:
            result = audit(archive["world"])
        with args.path.open("rb") as stream:
            digest = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        result["input_sha256"] = digest.hexdigest()
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, OSError, TypeError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
