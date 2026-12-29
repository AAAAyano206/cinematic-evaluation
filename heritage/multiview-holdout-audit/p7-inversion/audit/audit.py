#!/usr/bin/env python3
"""Read-only P7 audit of the 1200 Hz CSVs in the P6 simulation frame."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
P6 = ROOT.parent / "2026-12-28-rupture" / "search"
RATE = 1200
SHIFT = 0.85
CG = 0.56
MASS = 1550.
GRAVITY = 9.81
INERTIA = np.array([645., 2150., 2390.])
EPS = 1e-6
CASE_NUMBERS = (31, 32, 33, 34, 35, 36, 37, 42)
ROOF_POINTS = np.array([[-1.10, .61, 1.37], [-1.10, -.61, 1.37],
                        [.53, .61, 1.42], [.53, -.61, 1.42]])
TRIP_POINTS = np.array([[x, y, CG - .43] for x in (1.568, -1.232)
                        for y in (.96, -.96)])
ROOF_CHANNELS = ("rl", "rr", "fl", "fr")
SIDECOLLISION_KEYS = ("door", "front", "pillar", "sill", "permanent", "force", "work")


@dataclass(frozen=True)
class Polyhedron:
    vertices: np.ndarray
    normals: np.ndarray
    edges: np.ndarray


def prism(low, high):
    """Extrude matching planar polygons; keep the sloped side faces if present."""
    bottom_edges = np.roll(low, -1, axis=0) - low
    top_edges = np.roll(high, -1, axis=0) - high
    upright_edges = high - low
    side_normals = np.cross(bottom_edges, upright_edges)
    return Polyhedron(np.vstack((low, high)), np.vstack(([0., 0., 1.], side_normals)),
                      np.vstack((bottom_edges, top_edges, upright_edges)))


def box(x_min, x_max, y_half, z_min, z_max):
    ring = np.array([[x_min, -y_half], [x_max, -y_half], [x_max, y_half], [x_min, y_half]])
    return prism(np.column_stack((ring, np.full(4, z_min))),
                 np.column_stack((ring, np.full(4, z_max))))


def curb_polyhedron(curb):
    angle = curb["angle"]
    tangent = np.array([np.cos(angle), -curb["side"] * np.sin(angle), 0.])
    inward = -curb["side"] * np.array([tangent[1], -tangent[0], 0.])
    origin = np.array([curb["x"], curb["y"], 0.])
    layers = [
        np.array([origin + station * tangent + depth * inward + [0., 0., height]
                  for station, depth in ((-curb["along"], curb["bevel"] * height),
                                         (curb["along"], curb["bevel"] * height),
                                         (curb["along"], curb["depth"]),
                                         (-curb["along"], curb["depth"]))])
        for height in (0., curb["height"])
    ]
    return prism(*layers)


def directions(vectors):
    """Remove parallel directions in local space, including reversed edges."""
    normalized = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    unique = []
    for vector in normalized:
        if all(abs(vector @ old) < 1. - 1e-12 for old in unique):
            unique.append(vector)
    return np.array(unique)


def rotation(yaw, pitch, roll):
    """In world axes, yaw left, positive pitch nose-up, right-handed roll."""
    cy, sy = np.cos(yaw), np.sin(yaw)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cr, sr = np.cos(roll), np.sin(roll)
    return np.stack((
        np.stack((cy * cp, -cy * sp * sr - sy * cr, -cy * sp * cr + sy * sr), axis=-1),
        np.stack((sy * cp, -sy * sp * sr + cy * cr, -sy * sp * cr - cy * sr), axis=-1),
        np.stack((sp, cp * sr, cp * cr), axis=-1),
    ), axis=-2)


def columns(rows, names):
    return np.column_stack([rows[name] for name in names])


def pose(track):
    # A and B both use the simulation CG. The .168 m forward axle midpoint
    # belongs to the shape or rendering origin, and must not also shift the CG.
    return rotation(track["yaw"], track["pitch"], track["roll"]), (
        columns(track, ("x", "y", "z")) + [0., 0., CG])


def occupied(shape, basis, center, local_origin=(0., 0., CG)):
    return (
        (shape.vertices - local_origin) @ basis.swapaxes(-1, -2) + center[:, None, :],
        directions(shape.normals) @ basis.swapaxes(-1, -2),
        directions(shape.edges) @ basis.swapaxes(-1, -2),
    )


def signed_sat(left, right):
    """Maximum unit-axis interval gap, using faces and every edge cross product."""
    lv, ln, le = left
    rv, rn, re = right
    cross = np.cross(le[:, :, None], re[:, None, :]).reshape(len(lv), -1, 3)
    lengths = np.linalg.norm(cross, axis=-1, keepdims=True)
    cross /= np.where(lengths > 1e-10, lengths, 1.)
    axes = np.concatenate((ln, rn, cross), axis=1)
    projections_l = lv @ axes.swapaxes(-1, -2)
    projections_r = rv @ axes.swapaxes(-1, -2)
    gaps = np.maximum(projections_l.min(axis=1) - projections_r.max(axis=1),
                      projections_r.min(axis=1) - projections_l.max(axis=1))
    gaps[:, ln.shape[1] + rn.shape[1]:] = np.where(lengths[:, :, 0] > 1e-10,
                                                  gaps[:, ln.shape[1] + rn.shape[1]:], -np.inf)
    return gaps.max(axis=1)


def runs(mask, time):
    indices = np.flatnonzero(mask)
    splits = np.flatnonzero(np.diff(indices) != 1) + 1
    return [[float(time[group[0]]), float(time[group[-1]])]
            for group in np.split(indices, splits) if group.size]


def gap_summary(gap, time, start):
    selected = time >= start
    index = int(np.flatnonzero(selected)[gap[selected].argmin()])
    return {
        "minimum_signed_sat_gap_m": float(gap[index]),
        "minimum_s": float(time[index]),
        "overlap_s": runs(selected & (gap < -EPS), time),
        "samples_overlap": int(np.count_nonzero(selected & (gap < -EPS))),
    }


# Outer box includes the P6 4.60 x 1.86 m rounded footprint, visual
# tires and P7 roof height. The inner shell deliberately trims its sides
# and nose, even relative to P7's [-1.92, 1.96] x [-.93, .93] shell.
OUTER = box(.168 - 2.30, .168 + 2.30, 1.04, -.05, 1.45)
SHELL = box(-1.92, 1.96, .93, .28, .65)
INNER = box(-1.84, 1.90, .82, .30, .62)


def geometry(a, b, curb, time, phases):
    pa, pb = pose(a), pose(b)
    av, bv = occupied(OUTER, *pa), occupied(OUTER, *pb)
    result = {}
    for name, shape in (("outer", OUTER), ("shell", SHELL), ("inner", INNER)):
        bodies = av, bv
        if shape is not OUTER:
            bodies = occupied(shape, *pa), occupied(shape, *pb)
        gap = signed_sat(*bodies)
        for phase, start in phases.items():
            result[f"ab_{name}_after_{phase}"] = gap_summary(gap, time, start)
    if curb is not None:
        count = len(time)
        fixed = occupied(curb, np.broadcast_to(np.eye(3), (count, 3, 3)),
                         np.zeros((count, 3)), local_origin=(0., 0., 0.))
        result["b_curb_outer"] = gap_summary(signed_sat(bv, fixed), time, 0.)
        result["a_curb_outer"] = gap_summary(signed_sat(av, fixed), time, 0.)
    return result


def read_table(path):
    with path.open("rb") as source:
        payload = source.read()
    return np.genfromtxt(payload.splitlines(), names=True, delimiter=","), sha256(payload).hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def event_summary(value, time):
    return {
        "positive_csv_s": runs(value > EPS, time),
        "positive_120fps_s": runs(value[0:-1:10] > EPS, time[0:-1:10]),
        "peak_n": float(value.max()),
        "peak_s": float(time[value.argmax()]),
        "impulse_ns": float(value[:-1].sum() / RATE),
    }


def check_trip(a, case_curb, state, time):
    orientations, center = pose(a)
    points = (TRIP_POINTS - [0., 0., CG]) @ orientations.swapaxes(-1, -2) + center[:, None, :]
    angle = case_curb["angle"]
    tangent = np.array([np.cos(angle), -case_curb["side"] * np.sin(angle), 0.])
    outward = case_curb["side"] * np.array([tangent[1], -tangent[0], 0.])
    up = np.array([0., 0., 1.])
    normal = outward + case_curb["bevel"] * up
    normal /= np.linalg.norm(normal)
    axes = np.vstack((normal, -outward, tangent, -tangent, up, -up))
    limits = np.array([0., case_curb["depth"], case_curb["along"], case_curb["along"],
                       case_curb["height"], .04])
    origin = np.array([case_curb["x"], case_curb["y"], 0.])
    face_margin = (points - origin) @ axes.T - limits
    nearest_face = face_margin.argmax(axis=-1)
    margin = face_margin.max(axis=-1)
    loaded = state["trip"] > EPS
    check(np.all(margin[loaded].min(axis=1) < 1e-6), "Curb loads with all A trip points outside")
    result = []
    for beginning, end in runs(loaded, time):
        i, j = round(beginning * RATE), round(end * RATE)
        active = margin[i:j + 1] < -EPS
        first = int(margin[i].argmin())
        position = points[i, first] - margin[i, first] * axes[nearest_face[i, first]]
        result.append({
            "interval_s": [beginning, end],
            "first_contact_estimate_world_xyz_m": position.tolist(),
            "first_proxy": ("front_left", "front_right", "rear_left", "rear_right")[first],
            "candidate_faces_while_positive": [
                name for index, name in enumerate(("bevel", "back", "positive_end", "negative_end", "top", "base"))
                if np.any(active & (nearest_face[i:j + 1] == index))
            ],
            "maximum_proxy_penetration_m": float(-margin[i:j + 1].min()),
        })
    return result


def check_roof(a, state, time):
    orientations, center = pose(a)
    load = columns(state, [f"load_{side}" for side in ROOF_CHANNELS])
    crush = columns(state, [f"roof_{side}" for side in ROOF_CHANNELS])
    check(np.allclose(load.sum(axis=1), state["load"], atol=4e-9, rtol=0),
          "Roof channel sum differs from total force")
    check(np.max(abs(crush.max(axis=1) - state["roof"])) <= 1e-9,
          "Roof channel maximum differs from exported crush")
    check(np.all(np.diff(crush, axis=0) >= -1e-9), "Roof crush healed")
    result = {}
    for label, order in (("header", (0, 1, 2, 3)), ("swapped_left_right", (1, 0, 3, 2))):
        points = np.broadcast_to(ROOF_POINTS[list(order)] - [0., 0., CG], (*crush.shape, 3)).copy()
        points[:, :, 2] -= crush
        heights = (points @ orientations.swapaxes(-1, -2))[:, :, 2] + center[:, None, 2]
        loaded = load > EPS
        result[label] = {
            "highest_loaded_anchor_z_m": float(heights[loaded].max()) if loaded.any() else None,
            "loaded_samples_above_road": int(np.count_nonzero(loaded & (heights > 1e-6))),
            "minimum_anchor_z_m": float(heights.min()),
        }
    plastic = runs(state["roof"] > EPS, time)
    load_start = np.flatnonzero(state["load"] > EPS)
    result["first_permanent_crush_s"] = plastic[0][0] if plastic else None
    if plastic:
        check(plastic[0][0] >= time[load_start[0]], "Roof took a set before first load")
    result["final_local_crush_m_in_csv_order"] = crush[-1].tolist()
    return result


def motion(a, a_control, state, mu, handoff_s, time):
    orientations, center = pose(a)
    velocity_xy = np.hypot(a["vx"], a["vy"])
    vz = np.gradient(center[:, 2], 1 / RATE)
    rotation_rate = np.gradient(orientations, 1 / RATE, axis=0)
    skew = orientations.transpose(0, 2, 1) @ rotation_rate
    omega_approx = np.column_stack((skew[:, 2, 1] - skew[:, 1, 2],
                                   skew[:, 0, 2] - skew[:, 2, 0],
                                   skew[:, 1, 0] - skew[:, 0, 1])) / 2
    energy = (.5 * MASS * (velocity_xy ** 2 + vz ** 2)
              + .5 * (omega_approx ** 2) @ INERTIA + MASS * GRAVITY * center[:, 2])
    roll = np.degrees(a["roll"])
    range_07 = time >= 3.3 - 1e-9
    handoff = round(RATE * handoff_s)
    curb_indices = np.flatnonzero(state["trip"] > EPS)
    roof_indices = np.flatnonzero(state["load"] > EPS)
    result = {
        "final_roll_deg": float(roll[-1]),
        "maximum_absolute_roll_deg": float(abs(roll).max()),
        "first_roll_past_45_deg_s": next((float(t) for t, value in zip(time, roll) if abs(value) >= 45), None),
        "final_horizontal_speed_ms": float(velocity_xy[-1]),
        "last_0_7_s_xy_distance_m": float(np.linalg.norm(np.diff(center[range_07, :2], axis=0), axis=1).sum()),
        "last_0_7_s_min_roof_load_n": float(state["load"][range_07].min()),
        "last_0_7_s_speed_start_end_ms": velocity_xy[range_07][[0, -1]].tolist(),
        "first_csv_difference_from_a31_s": next((float(t) for t, x, y in zip(time, a, a_control) if x != y), None),
        "handoff_pose_step_before_after_m": np.linalg.norm(np.diff(center[handoff - 1:handoff + 2], axis=0), axis=1).tolist(),
        "approx_body_mechanical_energy_at_handoff_j": float(energy[handoff]),
        "approx_body_mechanical_energy_final_j": float(energy[-1]),
        "approx_roof_friction_work_j": float(mu * np.sum(state["load"][:-1] * state["slip"][:-1]) / RATE),
    }
    if curb_indices.size:
        before, after = curb_indices[[0, -1]] + [-1, 1]
        result["approx_body_energy_delta_across_curb_j"] = float(energy[after] - energy[before])
        result["approx_body_energy_gain_after_curb_from_running_min_j"] = float(
            np.max(energy[after:] - np.minimum.accumulate(energy[after:])))
    if roof_indices.size:
        result["approx_body_energy_at_first_roof_load_j"] = float(energy[roof_indices[0]])
    return result


def analyze_case(directory, metadata, original, control, number):
    tables, digests = {}, {}
    for suffix in ("a", "b", "pulse", "structure"):
        tables[suffix], digests[suffix] = read_table(directory / f"{number}{suffix}.csv")
    time = np.arange(RATE * 4 + 1) / RATE
    for suffix, table in tables.items():
        t_column = table.dtype.names[0]
        check(table.shape == time.shape and np.allclose(table[t_column], time, atol=5.1e-10, rtol=0),
              f"{number}{suffix}: time samples are misaligned")
        check(np.isfinite(columns(table, table.dtype.names)).all(), f"{number}{suffix}: non-finite value")
    a, b, pulse, state = (tables[key] for key in ("a", "b", "pulse", "structure"))
    handoff_s = metadata["handoff_s"]
    handoff_index = round(handoff_s * RATE)
    start = round(SHIFT * RATE)
    previous = {k: v[start:] for k, v in original.items()}
    first_a_length = len(previous["a"]) if number == 31 else handoff_index
    first_b_length = len(b)
    if "controls" in metadata:
        first_b_length = round(metadata["controls"]["switch_s"] * RATE) + 1
    for key, names, length in (
        ("a", a.dtype.names[1:], first_a_length),
        ("b", b.dtype.names[1:], min(first_b_length, len(previous["b"]))),
        ("pulse", pulse.dtype.names[1:], len(previous["pulse"])),
        ("structure", SIDECOLLISION_KEYS, len(previous["structure"])),
    ):
        check(np.array_equal(columns(tables[key][:length], names), columns(previous[key][:length], names)),
              f"{number}{key}: P6 source differs in the replayed interval")
    check(np.array_equal(b[:first_b_length], control["b"][:first_b_length]),
          f"{number}: B changed before the permitted controls")
    check(np.array_equal(pulse, control["pulse"]), f"{number}: pulse changed between controls")
    check(np.array_equal(columns(state, SIDECOLLISION_KEYS), columns(control["structure"], SIDECOLLISION_KEYS)),
          f"{number}: P6 structure changed between controls")
    check(np.allclose(pulse["a_depth"], state["door"], atol=1e-9, rtol=0),
          f"{number}: old door damage and pulse are inconsistent")
    first, last = np.flatnonzero(state["force"] > EPS)[[0, -1]]
    window = np.flatnonzero((state["pillar"] >= .029) & (state["force"] > EPS) & (state["work"] > 0))
    tail = state[last + 1:]
    memory = columns(tail, ("door", "front", "pillar", "sill", "permanent", "work"))
    check(np.max(np.ptp(memory, axis=0)) <= 1e-9, f"{number}: old side damage changed after unloading")
    curb = curb_polyhedron(metadata["curb"]) if number != 31 else None
    phases = {"unload": time[last + 1], "handoff": time[handoff_index]}
    if curb is not None:
        phases["curb_load"] = time[np.flatnonzero(state["trip"] > EPS)[0]]
    pose_names = ("x", "y", "z", "yaw", "pitch", "roll", "vx", "vy")
    check(np.array_equal(columns(a[[handoff_index]], pose_names),
                         columns(control["a"][[handoff_index]], pose_names)),
          f"{number}: pose or horizontal velocity jumps at the handoff")
    return {
        "sha256": digests,
        "handoff_s": float(time[handoff_index]),
        "curb_geometry": metadata["curb"] if curb is not None else None,
        "geometry": geometry(a, b, curb, time, phases),
        "side_force": event_summary(state["force"], time),
        "curb_force": event_summary(state["trip"], time),
        "curb_trip_proxy": check_trip(a, metadata["curb"], state, time) if curb is not None else [],
        "roof_force": event_summary(state["load"], time),
        "roof_geometry": check_roof(a, state, time),
        "old_damage": {
            "first_positive_force_s": float(time[first]),
            "last_positive_force_s": float(time[last]),
            "eligible_left_window_trigger_s": float(time[window[0]]) if window.size else None,
            "left_contact_body_station_m": float(pulse["a_local_x"][first]),
            "final_door_depth_m": float(state["permanent"][-1]),
            "final_front_depth_m": float(state["front"][-1]),
            "final_work_j": float(state["work"][-1]),
            "post_unload_channel_spans": np.ptp(memory, axis=0).tolist(),
        },
        "motion": motion(a, control["a"], state, metadata["roof_mu"], handoff_s, time),
        "copper_motion": {
            "maximum_absolute_yaw_deg": float(np.rad2deg(abs(b["yaw"])).max()),
            "final_yaw_deg": float(np.rad2deg(b["yaw"][-1])),
            "final_horizontal_speed_ms": float(np.hypot(b["vx"][-1], b["vy"][-1])),
        },
        "wheel_load_step_at_handoff_n": {
            name: float(a[name][handoff_index] - a[name][handoff_index - 1])
            for name in ("lf", "rf", "lr", "rrload")
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", nargs="*", type=int)
    parser.add_argument("--dynamics", type=Path, default=ROOT / "dynamics")
    parser.add_argument("--p6", type=Path, default=P6)
    args = parser.parse_args()
    cases = args.cases or [case for case in CASE_NUMBERS
                           if case < 37 or (args.dynamics / f"{case}a.csv").is_file()]
    check(all(case in CASE_NUMBERS for case in cases), "Case must be one of 31–37 or 42")
    metadata = json.loads((args.dynamics / "metrics.json").read_text())
    original = {key: read_table(args.p6 / f"20{key}.csv")[0]
                for key in ("a", "b", "pulse", "structure")}
    control = {key: read_table(args.dynamics / f"31{key}.csv")[0]
               for key in ("a", "b", "pulse", "structure")}
    result = {}
    for case in cases:
        if case in (37, 42):
            overrides = json.loads((args.dynamics / "37metrics.json").read_text())
            case_metadata = {**overrides, "handoff_s": overrides["handoff_a_s"]}
            if case == 42:
                del case_metadata["controls"]
                for suffix, source in (("a", 37), ("b", 36), ("pulse", 37), ("structure", 37)):
                    check((args.dynamics / f"42{suffix}.csv").read_bytes()
                          == (args.dynamics / f"{source}{suffix}.csv").read_bytes(),
                          f"42{suffix}: source data differs from {source}{suffix}")
        else:
            case_metadata = {**metadata["results"][str(case)], "curb": metadata["curb"],
                             "handoff_s": metadata["handoff_s"]}
        result[case] = analyze_case(args.dynamics, case_metadata, original, control, case)
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
