"""Independent 3D oriented-box overlap audit for two-car teacher trajectories."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


HZ = 120
FRAME_COUNT = 480
CG_M = .56
EPS_M = 1e-6
PARTS = ("aprons", "body", "cabin", "front-left-tire", "front-right-tire",
         "rear-left-tire", "rear-right-tire")
# Same frozen component envelopes as the historical rollover.COMPONENTS,
# expressed as local X, Y, and height above nominal road (metres).
BOUNDS = np.array([
    [[-2.24, 2.53], [-.70, .70], [.24, .68]],
    [[-1.78, 1.97], [-.94, .94], [.34, .92]],
    [[-1.30, .80], [-.73, .73], [.85, 1.42]],
    [[1.24, 1.90], [.72, .98], [0., .66]],
    [[1.24, 1.90], [-.98, -.72], [0., .66]],
    [[-1.56, -.90], [.72, .98], [0., .66]],
    [[-1.56, -.90], [-.98, -.72], [0., .66]],
])
CENTERS = BOUNDS.mean(axis=-1) - [0., 0., CG_M]
HALF = (BOUNDS[:, :, 1] - BOUNDS[:, :, 0]) / 2


def orientation(yaw, pitch, roll):
    """Local-to-world Rz(yaw) @ Ry(-pitch) @ Rx(roll); pitch positive nose-up."""
    cy, cp, cr = np.cos([yaw, pitch, roll])
    sy, sp, sr = np.sin([yaw, pitch, roll])
    return (
        np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
        @ np.array([[cp, 0, -sp], [0, 1, 0], [sp, 0, cp]])
        @ np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    )


def pair_margins(a_centers, a_half, a_axes, b_centers, b_half, b_axes):
    """3 face normals per box plus the 9 edge cross products, at unit length."""
    cross = np.cross(a_axes[:, None, :], b_axes[None, :, :]).reshape(-1, 3)
    axes = np.vstack([a_axes, b_axes, cross])
    lengths = np.linalg.norm(axes, axis=1)
    valid = lengths > 1e-10
    directions = axes[valid] / lengths[valid, None]
    a_radius = np.abs(directions @ a_axes.T) @ a_half.T
    b_radius = np.abs(directions @ b_axes.T) @ b_half.T
    offset = directions @ a_centers.T
    other = directions @ b_centers.T
    margins = np.abs(offset[:, :, None] - other[:, None, :])
    margins -= a_radius[:, :, None] + b_radius[:, None, :]
    return margins.max(axis=0)


def component_pose(car):
    matrix = orientation(*car[3:6])
    offset = car[:3] + [0., 0., CG_M]
    return CENTERS @ matrix.T + offset, HALF, matrix.T


def spans(mask):
    indices = np.flatnonzero(mask)
    if not len(indices):
        return []
    groups = np.split(indices, np.flatnonzero(np.diff(indices) > 1) + 1)
    return [(int(group[0]), int(group[-1])) for group in groups]


def audit(teacher, windows=()):
    if teacher.shape != (FRAME_COUNT, 28) or teacher.dtype.kind not in "fiu":
        raise ValueError("teacher must be real numeric data with shape (480, 28)")
    if not np.isfinite(teacher).all():
        raise ValueError("teacher contains nonfinite data")
    teacher = teacher.astype(np.float64, copy=False)
    margins = np.array([
        pair_margins(*component_pose(row[:10]), *component_pose(row[10:20]))
        for row in teacher
    ])
    flat = margins.reshape(FRAME_COUNT, -1)
    choices = flat.argmin(axis=1)
    best = flat[np.arange(FRAME_COUNT), choices]
    structure = margins[:, :3, :3].min(axis=(1, 2))
    loads = teacher[:, 25]
    if (loads < 0).any():
        raise ValueError("teacher[:, 25] must record nonnegative side-load peaks")
    loaded = loads > 0
    overlapping = best < -EPS_M
    pairs = (margins < -EPS_M).sum(axis=(1, 2))

    def frame_row(i):
        j, k = divmod(int(choices[i]), len(PARTS))
        return {"frame": i, "time_s": i / HZ, "signed_sat_m": float(best[i]),
                "penetration_m": float(-best[i]) if overlapping[i] else 0.,
                "A_component": PARTS[j], "B_component": PARTS[k],
                "overlap_pair_count": int(pairs[i]), "side_peak_n": float(loads[i]),
                "body_only_signed_sat_m": float(structure[i])}

    def summarize(start, end):
        section = slice(start, end + 1)
        body_peak = start + int(structure[section].argmin())
        return {"frames_inclusive": [start, end],
                "overlap_frame_count": int(overlapping[section].sum()),
                "force_frame_count": int(loaded[section].sum()),
                "body_only_overlap_frame_count": int((structure[section] < -EPS_M).sum()),
                "body_only_min_signed_sat_m": float(structure[body_peak]),
                "body_only_min_frame": body_peak,
                "worst": frame_row(start + int(best[section].argmin()))}

    force_events = [summarize(*span) for span in spans(loaded)]
    geometry = [summarize(*span) for span in spans(overlapping)]
    handoff = int(np.ceil(1.475 * HZ))
    return {
        "schema": "double-car-clearance-v1",
        "frame_count": FRAME_COUNT, "sample_hz": HZ, "overlap_tolerance_m": EPS_M,
        "part_order": list(PARTS), "component_bounds_xyz_m_above_nominal_road": BOUNDS.tolist(),
        "full_clip": summarize(0, FRAME_COUNT - 1),
        "initial_side_load": force_events[0] if force_events else None,
        "subsequent_side_load": force_events[1:],
        "geometric_overlap": geometry,
        "geometric_reentries": geometry[1:],
        "post_handoff": summarize(handoff, FRAME_COUNT - 1),
        "post_handoff_overlap_without_side_load": [
            summarize(int(start + handoff), int(end + handoff))
            for start, end in spans((overlapping & ~loaded)[handoff:])
        ],
        "explicit_windows": {name: summarize(start, end) for name, start, end in windows},
        "frames": [frame_row(frame) for frame in range(FRAME_COUNT)],
    }


def parse_window(spec):
    try:
        name, bounds = spec.split("=", 1)
        start, end = map(int, bounds.split(":"))
        if not name or not 0 <= start <= end < FRAME_COUNT:
            raise ValueError
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use NAME=START:END with 0 <= START <= END < 480") from exc
    return name, start, end


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="motion.npz with a (480, 28) teacher array")
    parser.add_argument("--window", type=parse_window, action="append", default=[],
                        help="optional inclusive window NAME=START:END; repeat for comparison")
    args = parser.parse_args()
    if len({entry[0] for entry in args.window}) != len(args.window):
        parser.error("--window names must be distinct")
    try:
        with np.load(args.path, allow_pickle=False) as archive:
            result = audit(archive["teacher"], args.window)
        result["input_sha256"] = hashlib.sha256(args.path.read_bytes()).hexdigest()
        print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
