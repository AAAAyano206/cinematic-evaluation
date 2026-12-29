"""CPU audit of rigid rim envelopes and local wheel travel from motion.npz."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


FPS = 120
FRAMES = 480
RADIUS = .205
HALF = .083
CG = .56
EPS = 1e-6
HUB = np.array([[1.47, .775, -.25], [1.47, -.775, -.25],
                [-1.28, .775, -.25], [-1.28, -.775, -.25]])
WHEELS = ("FL", "FR", "RL", "RR")
ORIGIN = np.array([63.91308799983359, -.4953785852695046, 0.])
ANGLE = .7926187471506534
SPAN = .981117198022133
DEPTH = .46701759108334673
HEIGHT = .37731352270115165
BEVEL = .615
EDGES = np.array([(i, (i + 1) % 4) for i in range(4)]
                 + [(i+4, (i+1) % 4+4) for i in range(4)]
                 + [(i, i+4) for i in range(4)])
BODY_NAMES = ("aprons", "body", "cabin")
BODY_LIMITS = np.array([
    [[-2.24, 2.53], [-.70, .70], [.24, .68]],
    [[-1.78, 1.97], [-.94, .94], [.34, .92]],
    [[-1.30, .80], [-.73, .73], [.85, 1.42]],
])
BODY_LOCAL = np.array([
    [[x, y, z-CG] for z in box[2] for x, y in
     [(box[0,0],box[1,0]), (box[0,1],box[1,0]),
      (box[0,1],box[1,1]), (box[0,0],box[1,1])]]
    for box in BODY_LIMITS
])
BODY_CENTERS = BODY_LOCAL.mean(axis=1)
BODY_RADII = np.linalg.norm(BODY_LOCAL[:, 0] - BODY_CENTERS, axis=-1)


def curb_vertices(height, shift, yaw):
    along = np.array([np.cos(yaw), np.sin(yaw), 0.])
    inward = np.array([along[1], -along[0], 0.])
    return np.array([
        ORIGIN + shift + x*along + y*inward + [0., 0., z]
        for z in (0., height)
        for x, y in ((-SPAN, BEVEL*z), (SPAN, BEVEL*z), (SPAN, DEPTH), (-SPAN, DEPTH))
    ])


def rotation(yaw, pitch, roll):
    cy, cp, cr = np.cos([yaw, pitch, roll])
    sy, sp, sr = np.sin([yaw, pitch, roll])
    return np.array([
        [cy*cp, -cy*sp*sr-sy*cr, -cy*sp*cr+sy*sr],
        [sy*cp, -sy*sp*sr+cy*cr, -sy*sp*cr-cy*sr],
        [sp, cp*sr, cp*cr],
    ])


def _cross(a, b):
    return a[0]*b[1] - a[1]*b[0]


def _hull(points):
    """Convex hull of the clipped polyhedron's projected vertices, in order."""
    sorted_points = sorted(set(map(tuple, points)))
    if len(sorted_points) <= 2:
        return np.array(sorted_points)
    chains = []
    for order in (sorted_points, reversed(sorted_points)):
        chain = []
        for p in order:
            while len(chain) >= 2:
                a, b = chain[-2:]
                if _cross((b[0]-a[0], b[1]-a[1]), (p[0]-b[0], p[1]-b[1])) > 0.:
                    break
                chain.pop()
            chain.append(p)
        chains.extend(chain[:-1])
    return np.array(chains)


def cylinder_radial_margin(vertices):
    """Finite cylinder vs a convex eight-vertex object in axle-local coordinates.

    Clip the solid to the axial slab, project onto XZ, and find the closest
    point of that convex polygon to the origin. None means axial separation.
    """
    axial = vertices[:, 1]
    if axial.min() >= HALF - EPS or axial.max() <= -HALF + EPS:
        return None
    clipped = [vertices[np.abs(axial) <= HALF][:, [0, 2]]]
    starts, ends = vertices[EDGES[:, 0]], vertices[EDGES[:, 1]]
    for limit in (-HALF, HALF):
        mask = (starts[:, 1] - limit) * (ends[:, 1] - limit) < 0.
        a, b = starts[mask], ends[mask]
        if len(a):
            ratio = (limit - a[:, 1]) / (b[:, 1] - a[:, 1])
            cross = a + (b-a) * ratio[:, None]
            clipped.append(cross[:, [0, 2]])
    hull = _hull(np.concatenate(clipped))
    if len(hull) == 1:
        return float(np.linalg.norm(hull[0]) - RADIUS)
    edge = np.roll(hull, -1, axis=0) - hull
    if len(hull) > 2 and np.all(edge[:, 1]*hull[:, 0] - edge[:, 0]*hull[:, 1] >= 0.):
        return -RADIUS
    t = np.clip(-np.sum(hull*edge, axis=1) / np.sum(edge*edge, axis=1), 0., 1.)
    return float(np.linalg.norm(hull + t[:, None]*edge, axis=1).min() - RADIUS)


def _extreme(values, minimum):
    valid = [(i, float(v)) for i, v in enumerate(values) if v is not None]
    if not valid:
        return None
    i, val = (min if minimum else max)(valid, key=lambda item: item[1])
    return {"frame": i, "time_s": i/FPS, "m": val}


def _negative(values):
    return [i for i, v in enumerate(values) if v is not None and v < -EPS]


def _finite_shape(name, arr, shape):
    if arr.shape != shape or arr.dtype.kind not in "fiu" or not np.isfinite(arr).all():
        raise ValueError(f"{name} must be a finite real array of shape {shape}")
    return arr.astype(np.float64, copy=False)


def audit(teacher, mounts, mounts_b=None, *, wheel_count=2, height=HEIGHT, shift=(0., 0., 0.),
          yaw=ANGLE, curb=True):
    teacher = _finite_shape("teacher", teacher, (FRAMES, 28))
    mount_a = _finite_shape("mounts", mounts, (FRAMES, 4, 3))
    mount_b = (np.zeros_like(mount_a) if mounts_b is None else
               _finite_shape("mounts_b", mounts_b, (FRAMES, 4, 3)))
    if wheel_count not in (2, 4):
        raise ValueError("wheel_count must be 2 or 4")
    if not np.isfinite([height, *shift, yaw]).all() or not 0. < height < DEPTH / BEVEL:
        raise ValueError("invalid finite curb geometry")
    block = curb_vertices(height, shift, yaw)
    positions = (teacher[:, :3] + [0., 0., CG], teacher[:, 10:13] + [0., 0., CG])
    mats = tuple(np.array([rotation(*r) for r in teacher[:, k+3:k+6]]) for k in (0, 10))
    hubs = tuple(np.einsum("fij,fwj->fwi", mat, HUB + mount) + pos[:, None]
                 for mat, mount, pos in zip(mats, (mount_a, mount_b), positions))
    nominal = tuple(np.einsum("fij,wj->fwi", mat, HUB) + pos[:, None]
                    for mat, pos in zip(mats, positions))
    body_vertices = tuple(np.einsum("fij,bvj->fbvi", mat, BODY_LOCAL) + pos[:, None, None]
                          for mat, pos in zip(mats, positions))
    body_centers = tuple(np.einsum("fij,bj->fbi", mat, BODY_CENTERS) + pos[:, None]
                         for mat, pos in zip(mats, positions))
    curb_load = teacher[:, 26] > 0.
    side_load = teacher[:, 25] > 0.
    source_tags = ("exported", "nominal-zero-offset" if mounts_b is None else "exported")
    cars = {}
    for car, name in enumerate(("A", "B")):
        other = 1 - car
        mount = (mount_a, mount_b)[car]
        axis_z = np.abs(mats[car][:, 2, 1])
        ground_gap = hubs[car][:, :, 2] - (
            RADIUS * np.sqrt(np.maximum(0., 1.-axis_z**2)) + HALF*axis_z
        )[:, None]
        nominal_ground_gap = ground_gap - hubs[car][:, :, 2] + nominal[car][:, :, 2]
        parts = {}
        for i in range(wheel_count):
            clearance, locked, cross_car, cross_part = [], [], [], []
            for f in range(FRAMES):
                center, local = hubs[car][f, i], mats[car][f]
                clearance.append(cylinder_radial_margin((block-center) @ local) if curb else None)
                lock_center = nominal[car][f, i]
                locked.append(cylinder_radial_margin((block-lock_center) @ local) if curb else None)
                broad = np.linalg.norm(body_centers[other][f]-center, axis=-1)
                candidates = []
                for j in np.flatnonzero(broad <= BODY_RADII + np.hypot(RADIUS, HALF)):
                    value = cylinder_radial_margin((body_vertices[other][f, j]-center) @ local)
                    if value is not None:
                        candidates.append((value, BODY_NAMES[j]))
                value, section = min(candidates) if candidates else (None, None)
                cross_car.append(value)
                cross_part.append(section)
            step = np.r_[0., np.linalg.norm(np.diff(mount[:, i], axis=0), axis=-1)]
            travel = np.linalg.norm(mount[:, i], axis=-1)
            sub = _negative(cross_car)
            in_curb = _negative(clearance)
            opponent_peak = _extreme(cross_car, True)
            if opponent_peak:
                opponent_peak["part"] = cross_part[opponent_peak["frame"]]
            parts[WHEELS[i]] = {
                "minimum_road_gap": _extreme(ground_gap[:, i], True),
                "road_penetration_frames": _negative(ground_gap[:, i]),
                "minimum_curb_radial_margin": _extreme(clearance, True),
                "curb_intrusion_frames": in_curb,
                "curb_intrusion_at_teacher_curb_load_frames": [f for f in in_curb if curb_load[f]],
                "opposite_body_candidate_min_radial_margin": opponent_peak,
                "opposite_body_intrusion_frames": sub,
                "opposite_body_intrusion_at_side_load_frames": [f for f in sub if side_load[f]],
                "opposite_body_intrusion_post_handoff_frames": [f for f in sub if f >= 177],
                "fixed_hub_same_body_pose": {
                    "minimum_road_gap": _extreme(nominal_ground_gap[:, i], True),
                    "minimum_curb_radial_margin": _extreme(locked, True),
                    "curb_intrusion_frames": _negative(locked),
                },
                "maximum_local_mount_offset": _extreme(travel, False),
                "maximum_local_mount_step": _extreme(step, False),
                "local_mount_min_xyz_m": mount[:, i].min(axis=0).tolist(),
                "local_mount_max_xyz_m": mount[:, i].max(axis=0).tolist(),
                "series": {
                    "road_gap_m": ground_gap[:, i].tolist(), "curb_radial_margin_m": clearance,
                    "opposite_body_radial_margin_m": cross_car, "mount_xyz_m": mount[:, i].tolist(),
                    "mount_step_m": step.tolist(), "fixed_hub_curb_radial_margin_m": locked,
                },
            }
        front_track = np.linalg.norm((HUB+mount)[:, 0] - (HUB+mount)[:, 1], axis=-1)
        parts_track = {"min": _extreme(front_track, True), "max": _extreme(front_track, False)}
        cars[name] = {"mount_source": source_tags[car], "front_track": parts_track, "wheels": parts}
    sphere_margins = np.linalg.norm(
        hubs[0][:, :wheel_count, None] - hubs[1][:, None, :wheel_count], axis=-1
    ) - 2*np.hypot(RADIUS, HALF)
    sphere_flat = sphere_margins.min(axis=(1, 2))
    closest = _extreme(sphere_flat, True)
    a, b = np.unravel_index(sphere_margins[closest["frame"]].argmin(), (wheel_count, wheel_count))
    closest["wheels"] = [WHEELS[a], WHEELS[b]]
    return {"schema": "rigid-rim-audit-v1", "sample_hz": FPS, "frames": FRAMES,
            "radius_m": RADIUS, "half_width_m": HALF, "overlap_tolerance_m": EPS,
            "hub_local_m": HUB.tolist(), "wheel_order": list(WHEELS[:wheel_count]),
            "curb": None if not curb else {"height_m": height, "shift_xyz_m": list(shift),
                                         "yaw_rad": yaw, "nominal_origin_xyz_m": ORIGIN.tolist()},
            "cross_rim_sphere_lower_bound": closest,
            "cross_rim_sphere_candidate_frames": np.flatnonzero(sphere_flat <= 0.).tolist(),
            "side_load_frames": np.flatnonzero(side_load).tolist(),
            "curb_load_frames": np.flatnonzero(curb_load).tolist(), "cars": cars}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--wheels", choices=("front", "all"), default="front")
    parser.add_argument("--curb-height", type=float, default=HEIGHT)
    parser.add_argument("--curb-shift", type=float, nargs=3, default=(0., 0., 0.))
    parser.add_argument("--curb-yaw", type=float, default=ANGLE)
    parser.add_argument("--no-curb", action="store_true")
    args = parser.parse_args()
    try:
        with np.load(args.path, allow_pickle=False) as data:
            result = audit(data["teacher"], data["mounts"], data.get("mounts_b"),
                           wheel_count=2 if args.wheels == "front" else 4,
                           height=args.curb_height, shift=args.curb_shift,
                           yaw=args.curb_yaw, curb=not args.no_curb)
        result["input_sha256"] = hashlib.sha256(args.path.read_bytes()).hexdigest()
        print(json.dumps(result, separators=(",", ":"), allow_nan=False))
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
