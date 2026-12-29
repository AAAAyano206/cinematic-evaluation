"""Independent NumPy checks of exported Tandem trajectories."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

import numpy as np


COLUMNS = "t x y yaw vx vy r steer fl fr rl rr pitch roll z lf rf lr rrload".split()
HZ = 1200
FPS = 120
TICKS = 4 * HZ + 1
GEOMETRY_EPS_M = 1e-5
CENTER_MARGIN_M = 0.02
STAGES = ("1", "2", "3", "4", "5", "6", "6-off")


@dataclass(frozen=True)
class Geometry:
    radius: float
    length: float = 4.60
    width: float = 1.86
    mid_x: float = 0.168
    wheelbase: float = 2.80
    half_track: float = 0.86
    rolling_radius: float = 0.330

    def __post_init__(self):
        if not 0 <= self.radius < min(self.length, self.width) / 2:
            raise ValueError("corner radius must be below the smaller half extent")


def motion_dir(folder):
    folder = Path(folder)
    return folder / "motion" if (folder / "motion").is_dir() else folder


def paths_for(folder, stage):
    stage = str(stage)
    if stage not in STAGES + ("7","7-off","8","8-off","8-straight"):
        raise ValueError(f"stage must be one of {STAGES}, got {stage!r}")
    number, _, variant = stage.partition("-")
    suffix = f"-{variant}" if variant else ""
    folder = motion_dir(folder)
    return tuple(folder / f"{number}{car}{suffix}.csv" for car in "ab")


def load_csv(path):
    with path.open() as stream:
        if stream.readline().strip().split(",") != COLUMNS:
            raise ValueError(f"{path.name}: unexpected columns")
        rows = np.loadtxt(stream, delimiter=",", ndmin=2)
    if rows.shape != (TICKS, len(COLUMNS)) or not np.isfinite(rows).all():
        raise ValueError(f"{path.name}: expected {TICKS} finite rows, got {rows.shape}")
    clock = np.arange(TICKS) / HZ
    if not np.allclose(rows[:, 0], clock, atol=5.1e-10, rtol=0):
        raise ValueError(f"{path.name}: mismatched {HZ} Hz clock")
    return rows


def load_pair(folder, stage):
    return tuple(load_csv(path) for path in paths_for(folder, stage))


def local_to_world(rows, points):
    xy, yaw = rows[:, 1:3], rows[:, 3]
    forward = np.column_stack((np.cos(yaw), np.sin(yaw)))
    left = np.column_stack((-forward[:, 1], forward[:, 0]))
    return (
        xy[:, None, :]
        + points[None, :, 0, None] * forward[:, None, :]
        + points[None, :, 1, None] * left[:, None, :]
    )


def core_vertices(rows, geometry):
    hx = geometry.length / 2 - geometry.radius
    hy = geometry.width / 2 - geometry.radius
    points = np.array([[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]])
    points[:, 0] += geometry.mid_x
    return local_to_world(rows, points)


def hull_outline(geometry, arc_samples=10):
    hx = geometry.length / 2 - geometry.radius
    hy = geometry.width / 2 - geometry.radius
    centers = ((hx, hy), (-hx, hy), (-hx, -hy), (hx, -hy))
    arcs = []
    for index, (x, y) in enumerate(centers):
        angles = np.linspace(index * np.pi / 2, (index + 1) * np.pi / 2, arc_samples)
        arcs.append(np.column_stack((
            x + geometry.mid_x + geometry.radius * np.cos(angles),
            y + geometry.radius * np.sin(angles),
        )))
    return np.concatenate(arcs)


def nearest_vertex_edge(vertices, polygon):
    edges = np.roll(polygon, -1, axis=1) - polygon
    offsets = vertices[:, :, None, :] - polygon[:, None, :, :]
    fraction = np.einsum("nvex,nex->nve", offsets, edges)
    fraction /= np.einsum("nex,nex->ne", edges, edges)[:, None, :]
    closest = polygon[:, None, :, :] + np.clip(fraction, 0, 1)[..., None] * edges[:, None]
    delta = closest - vertices[:, :, None, :]
    d2 = np.einsum("nvex,nvex->nve", delta, delta)
    row = np.arange(len(vertices))
    vertex, edge = np.divmod(np.argmin(d2.reshape(len(vertices), 16), axis=1), 4)
    return d2[row, vertex, edge], vertices[row, vertex], closest[row, vertex, edge]


def footprint_gap(a, b, geometry):
    """Return signed gap and facing points for two rounded planar rectangles."""
    core_a, core_b = core_vertices(a, geometry), core_vertices(b, geometry)
    axes = np.concatenate(
        [(p[:, [1, 2], :] - p[:, [0, 1], :]) for p in (core_a, core_b)], axis=1
    )
    axes /= np.linalg.norm(axes, axis=2, keepdims=True)
    proj_a = np.einsum("nvx,nkx->nkv", core_a, axes)
    proj_b = np.einsum("nvx,nkx->nkv", core_b, axes)
    ahead = proj_b.min(axis=2) - proj_a.max(axis=2)
    behind = proj_a.min(axis=2) - proj_b.max(axis=2)
    oriented_separation = np.concatenate((ahead, behind), axis=1)
    limiting_axis = oriented_separation.argmax(axis=1)
    row = np.arange(len(a))
    separation = oriented_separation[row, limiting_axis]

    d2_a, vert_a, edge_b = nearest_vertex_edge(core_a, core_b)
    d2_b, vert_b, edge_a = nearest_vertex_edge(core_b, core_a)
    use_a = (d2_a < d2_b)[:, None]
    point_a = np.where(use_a, vert_a, edge_a)
    point_b = np.where(use_a, edge_b, vert_b)
    distance = np.sqrt(np.minimum(d2_a, d2_b))
    normal = (point_b - point_a) / np.maximum(distance[:, None], 1e-12)

    # For intersecting cores use the minimum-translation axis and the common
    # interval of the opposing support features as a geometric witness.
    overlap = separation <= 0
    if overlap.any():
        k = limiting_axis[overlap]
        axis = axes[overlap, k % 4] * np.where(k < 4, 1, -1)[:, None]
        tangent = np.column_stack((-axis[:, 1], axis[:, 0]))
        ca, cb = core_a[overlap], core_b[overlap]
        approach_a = np.einsum("nvx,nx->nv", ca, axis)
        approach_b = np.einsum("nvx,nx->nv", cb, axis)
        da, db = approach_a.max(axis=1), approach_b.min(axis=1)
        ta, tb = [np.einsum("nvx,nx->nv", core, tangent) for core in (ca, cb)]
        feature_a = np.isclose(approach_a, da[:, None], atol=1e-8, rtol=0)
        feature_b = np.isclose(approach_b, db[:, None], atol=1e-8, rtol=0)
        low = np.maximum(
            np.where(feature_a, ta, np.inf).min(axis=1),
            np.where(feature_b, tb, np.inf).min(axis=1),
        )
        high = np.minimum(
            np.where(feature_a, ta, -np.inf).max(axis=1),
            np.where(feature_b, tb, -np.inf).max(axis=1),
        )
        common = ((low + high) / 2)[:, None] * tangent
        point_a[overlap] = da[:, None] * axis + common
        point_b[overlap] = db[:, None] * axis + common
        normal[overlap] = axis

    gap = np.where(overlap, separation, distance) - 2 * geometry.radius
    return gap, point_a + normal * geometry.radius, point_b - normal * geometry.radius


def at(index):
    index = int(index)
    return {"tick": index, "time_s": round(index / HZ, 9), "frame_120fps": index / (HZ // FPS)}


def peak(series):
    index = int(np.argmax(np.abs(series)))
    return {**at(index), "value": float(series[index])}


def first(mask):
    ticks = np.flatnonzero(mask)
    return at(ticks[0]) if ticks.size else None


def span(mask):
    ticks = np.flatnonzero(mask)
    if not ticks.size:
        return None
    return {
        "first": at(ticks[0]), "last": at(ticks[-1]), "ticks": int(ticks.size),
        "runs": int(1 + np.count_nonzero(np.diff(ticks) > 1)),
    }


def speed(rows):
    return np.hypot(rows[:, 4], rows[:, 5])


def world_velocity(rows):
    return np.column_stack((
        rows[:, 4] * np.cos(rows[:, 3]) - rows[:, 5] * np.sin(rows[:, 3]),
        rows[:, 4] * np.sin(rows[:, 3]) + rows[:, 5] * np.cos(rows[:, 3]),
    ))


def track_metrics(path, rows, contact_ticks):
    world_v = world_velocity(rows)
    yaw = np.unwrap(rows[:, 3])
    position_step = np.diff(rows[:, 1:3], axis=0)
    yaw_step = np.diff(yaw)
    wheels = rows[:, 8:12]
    wheel_step = np.diff(wheels, axis=0)
    position_error = np.linalg.norm(
        position_step - (world_v[:-1] + world_v[1:]) / (2 * HZ), axis=1
    )
    yaw_error = np.abs(yaw_step - (rows[:-1, 6] + rows[1:, 6]) / (2 * HZ))
    nearby = np.zeros(len(rows), dtype=bool)
    for tick in contact_ticks:
        nearby[max(0, tick - 2):tick + 3] = True
    ordinary = ~(nearby[1:] | nearby[:-1])
    velocity_step = np.linalg.norm(np.diff(world_v, axis=0), axis=1)
    yaw_rate_step = np.abs(np.diff(rows[:, 6]))
    s = speed(rows)
    beta_deg = np.degrees(np.arctan2(rows[:, 5], rows[:, 4]))

    def step_peak(values, mask=None):
        selected = np.arange(1, len(rows)) if mask is None else np.flatnonzero(mask) + 1
        if not len(selected):
            return None
        index = selected[np.argmax(np.abs(values[selected - 1]))]
        return {**at(index), "value": float(values[index - 1])}

    return {
        "sha256": sha256(path.read_bytes()).hexdigest(),
        "rows": len(rows),
        "start_xy_m": rows[0, 1:3].tolist(),
        "end_xy_m": rows[-1, 1:3].tolist(),
        "path_length_m": float(np.linalg.norm(position_step, axis=1).sum()),
        "speed_kmh": {"start": float(s[0] * 3.6), "end": float(s[-1] * 3.6),
                      "min": float(s.min() * 3.6), "peak": peak(s * 3.6)},
        "yaw_deg": {"peak": peak(np.degrees(yaw)), "end": float(np.degrees(yaw[-1]))},
        "yaw_rate_deg_s": {"peak": peak(np.degrees(rows[:, 6])),
                           "end": float(np.degrees(rows[-1, 6]))},
        "slip_deg": {"peak": peak(beta_deg), "end": float(beta_deg[-1])},
        "peak_abs_steer_deg": peak(np.degrees(rows[:, 7])),
        "peak_step_position_m": step_peak(np.linalg.norm(position_step, axis=1)),
        "peak_step_yaw_deg": step_peak(np.degrees(yaw_step)),
        "peak_position_residual_mm": step_peak(position_error * 1000),
        "peak_position_residual_away_from_contact_mm": step_peak(position_error * 1000, ordinary),
        "peak_yaw_residual_deg": step_peak(np.degrees(yaw_error)),
        "peak_yaw_residual_away_from_contact_deg": step_peak(np.degrees(yaw_error), ordinary),
        "peak_step_world_velocity_m_s": step_peak(velocity_step),
        "peak_step_world_velocity_away_from_contact_m_s": step_peak(velocity_step, ordinary),
        "peak_step_yaw_rate_deg_s": step_peak(np.degrees(yaw_rate_step)),
        "peak_step_yaw_rate_away_from_contact_deg_s": step_peak(np.degrees(yaw_rate_step), ordinary),
        "negative_forward_speed_ticks": int(np.count_nonzero(rows[:, 4] < -1e-6)),
        "wheel_reverse_steps_by_corner": np.count_nonzero(wheel_step < -1e-6, axis=0).tolist(),
        "wheel_load_range_n": [float(rows[:, 15:19].min()), float(rows[:, 15:19].max())],
    }


def snapshot(rows, index):
    vx, vy = rows[index, 4:6]
    return {
        "yaw_deg": float(np.degrees(rows[index, 3])),
        "yaw_rate_deg_s": float(np.degrees(rows[index, 6])),
        "speed_kmh": float(np.hypot(vx, vy) * 3.6),
        "vx_body_m_s": float(vx),
        "vy_body_m_s": float(vy),
        "slip_deg": float(np.degrees(np.arctan2(vy, vx))),
        "steer_deg": float(np.degrees(rows[index, 7])),
    }


def stage_metrics(folder, stage, pair, geometry, contact_ticks):
    a, b = pair
    gap, pa, pb = footprint_gap(a, b, geometry)
    overlap = gap <= GEOMETRY_EPS_M
    dx, dy = (a[:, 1:3] - b[:, 1:3]).T
    index = np.flatnonzero(gap <= gap.min() + 1e-9)[0]
    center_distance = np.hypot(dx, dy)
    center_index = int(center_distance.argmin())
    order = np.sign(dx[np.abs(dx) > CENTER_MARGIN_M])
    # The compact order sequence resolves dead bands; report actual source ticks.
    order_ticks = np.flatnonzero(np.abs(dx) > CENTER_MARGIN_M)
    order_events = {
        key: [at(tick) for tick in order_ticks[1:][np.diff(order) * direction > 0]]
        for key, direction in (("A_to_B", -1), ("B_to_A", 1))
    }
    same_lane = np.abs(dy) < geometry.width
    hull_a, hull_b = core_vertices(a, geometry), core_vertices(b, geometry)
    a_clear_of_b = hull_a[:, :, 0].min(axis=1) - hull_b[:, :, 0].max(axis=1) - 2 * geometry.radius
    same_lane_start = first(same_lane)
    closest = (pa[index] + pb[index]) / 2
    result = {
        "tracks": dict(zip("AB", (
            track_metrics(path, rows, contact_ticks)
            for path, rows in zip(paths_for(folder, stage), pair)
        ))),
        "center_distance_min_m": {**at(center_index), "value": float(center_distance[center_index])},
        "signed_gap_min_m": {**at(index), "value": float(gap.min()), "witness_world_xy_m": closest.tolist()},
        "near_or_overlapping_by_geometry": span(overlap),
        "penetration_beyond_tolerance": span(gap < -GEOMETRY_EPS_M),
        "longitudinal_order_A_minus_B": {
            "dx_start_m": float(dx[0]), "dx_end_m": float(dx[-1]),
            "dx_range_m": [float(dx.min()), float(dx.max())],
            "first_A_ahead": first(dx > CENTER_MARGIN_M),
            "first_B_ahead": first(dx < -CENTER_MARGIN_M),
            "first_A_rear_ahead_of_B_front": first(a_clear_of_b > CENTER_MARGIN_M),
            "changes_after_center_deadband": order_events,
        },
        "lateral_order_A_minus_B": {
            "dy_start_m": float(dy[0]), "dy_end_m": float(dy[-1]),
            "dy_range_m": [float(dy.min()), float(dy.max())],
            "first_center_lateral_gap_below_body_width": same_lane_start,
            "A_rear_clear_of_B_front_at_close_lateral_gap_m": (
                float(a_clear_of_b[same_lane_start["tick"]]) if same_lane_start else None
            ),
            "A_first_lateral_motion_beyond_5cm": first(np.abs(a[:, 2] - a[0, 2]) > .05),
            "B_first_lateral_motion_beyond_5cm": first(np.abs(b[:, 2] - b[0, 2]) > .05),
            "first_B_left_of_A": first(dy < -CENTER_MARGIN_M),
        },
    }
    event = result["near_or_overlapping_by_geometry"]
    if event:
        onset = event["first"]["tick"]
        times = {
            "minus_100ms": onset - 120, "pre_tick": onset - 1, "onset": onset,
            "plus_1_tick": onset + 1, "plus_100ms": onset + 120,
            "plus_250ms": onset + 300, "plus_500ms": onset + 600, "end": TICKS - 1,
        }
        result["at_geometry_onset"] = {
            name: {**at(tick), "A": snapshot(a, tick), "B": snapshot(b, tick),
                   "signed_gap_m": float(gap[tick]),
                   "visual_witness_world_xy_m": ((pa[tick] + pb[tick]) / 2).tolist()}
            for name, tick in times.items() if 0 <= tick < TICKS
        }
    return result


def counterfactual(active, off, onset):
    result = {}
    for car, on, absent in zip("AB", active, off):
        d_position = np.linalg.norm(on[:, 1:3] - absent[:, 1:3], axis=1)
        d_yaw = np.degrees(np.unwrap(on[:, 3]) - np.unwrap(absent[:, 3]))
        d_yaw_rate = np.degrees(on[:, 6] - absent[:, 6])
        d_speed = (speed(on) - speed(absent)) * 3.6
        delta = {
            "position_m": d_position, "yaw_deg": d_yaw, "yaw_rate_deg_s": d_yaw_rate,
            "speed_kmh": d_speed, "steer_deg": np.degrees(on[:, 7] - absent[:, 7]),
        }
        row_difference = np.any(np.abs(on[:, 1:] - absent[:, 1:]) > 5e-8, axis=1)
        times = {"end": TICKS - 1}
        if onset is not None:
            times.update({"minus_100ms": onset - 120, "pre_tick": onset - 1, "response_tick": onset,
                          "plus_1_tick": onset + 1, "plus_100ms": onset + 120,
                          "plus_250ms": onset + 300, "plus_500ms": onset + 600})
        result[car] = {
            "exact_csv_prefix_match_through_pre_tick": (
                bool(np.array_equal(on[:onset], absent[:onset])) if onset else None
            ),
            "first_difference_over_5e-8_any_column": first(row_difference),
            "first_position_difference_over_1mm": first(d_position > 0.001),
            "first_yaw_difference_over_0p01deg": first(np.abs(d_yaw) > 0.01),
            "first_speed_difference_over_0p01kmh": first(np.abs(d_speed) > 0.01),
            "peak_on_minus_off": {name: peak(values) for name, values in delta.items()},
            "on_minus_off_at_times": {
                label: {**at(tick), **{name: float(values[tick]) for name, values in delta.items()},
                        "on": snapshot(on, tick), "off": snapshot(absent, tick)}
                for label, tick in times.items() if 0 <= tick < TICKS
            },
        }
    return result


def contact_evidence(folder, active, off, geometry):
    """Locate the first dynamic response, then cross-check contact geometry."""
    different = np.logical_or.reduce([
        np.any(np.abs(on[:, 1:] - absent[:, 1:]) > 5e-8, axis=1)
        for on, absent in zip(active, off)
    ])
    response = first(different)
    source = motion_dir(folder) / "events.json"
    log = json.loads(source.read_text()) if source.is_file() else None
    evidence = {
        "first_csv_response": response,
        "logged_impact_count_by_stage": {stage: len(events) for stage, events in log.items()} if log else None,
    }
    if response is None or response["tick"] == 0:
        return evidence

    tick = response["tick"]
    before, after = [on[tick - 1:tick + 1] for on in active], [rows[tick - 1:tick + 1] for rows in off]
    on_gap, _, _ = footprint_gap(*before, geometry)
    off_gap, _, _ = footprint_gap(*after, geometry)
    evidence["pre_tick"] = at(tick - 1)
    evidence["bracket_signed_gap_m"] = {
        "on": on_gap.tolist(), "off": off_gap.tolist(),
    }
    if off_gap[0] >= 0 >= off_gap[1]:
        low, high = 0., 1.
        for _ in range(22):
            fraction = (low + high) / 2
            interpolated = [rows[:1] + fraction * np.diff(rows, axis=0) for rows in after]
            g, _, _ = footprint_gap(*interpolated, geometry)
            if g[0] > 0:
                low = fraction
            else:
                high = fraction
        t = (tick - 1 + fraction) / HZ
        _, pa, pb = footprint_gap(*interpolated, geometry)
        witness = ((pa + pb) / 2)[0]
        evidence["off_pose_zero_gap_interpolation"] = {
            "time_s": t, "world_xy_m": witness.tolist(), "frame_120fps": t * FPS,
        }
        if log and log.get("6"):
            hit = log["6"][0]
            evidence["log_first_impact_crosscheck"] = {
                "time_s": hit["t"], "world_xy_m": [hit["x"], hit["y"]],
                "time_difference_us": (hit["t"] - t) * 1e6,
                "point_difference_m": float(np.linalg.norm(witness - [hit["x"], hit["y"]])),
                "logged_yaw_rate_step_deg_s": np.degrees(
                    np.array(hit["yaw_rate_after_rad_s"]) - hit["yaw_rate_before_rad_s"]
                ).tolist(),
            }
    return evidence


def geometry_from_metadata(folder):
    body = json.loads((motion_dir(folder) / "summary.json").read_text())["body"]
    return Geometry(
        radius=body["corner_radius_m"], length=body["length_m"], width=body["width_m"],
        mid_x=body["axle_midpoint_forward_of_cg_m"],
    )


def motion_hashes_match(folder, stages):
    metadata = motion_dir(folder) / "summary.json"
    if not metadata.is_file():
        return None
    source = json.loads(metadata.read_text())["tracks"]
    for stage in STAGES:
        for car, path in zip("AB", paths_for(folder, stage)):
            entry = source[stage]["files"][path.name]
            expected = entry["sha256"] if isinstance(entry, dict) else entry
            if expected != stages[stage]["tracks"][car]["sha256"]:
                return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motion", type=Path, default=Path(__file__).resolve().parent.parent / "motion")
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("summary.json"))
    parser.add_argument("--radius", type=float, help="corner radius for a CSV-only preview in meters")
    args = parser.parse_args()

    start = perf_counter()
    geometry = geometry_from_metadata(args.motion) if args.radius is None else Geometry(radius=args.radius)
    pairs = {name: load_pair(args.motion, name) for name in STAGES}
    contact = contact_evidence(args.motion, pairs["6"], pairs["6-off"], geometry)
    response = contact["first_csv_response"]
    log_file = motion_dir(args.motion) / "events.json"
    events = json.loads(log_file.read_text()) if log_file.is_file() else {}
    contact_ticks = {
        name: [int(np.ceil(hit["t"] * HZ - 1e-8)) for hit in hits] for name, hits in events.items()
    }
    if response:
        for name in ("5", "6"):
            contact_ticks.setdefault(name, [response["tick"]])
    stages = {
        name: stage_metrics(args.motion, name, pair, geometry, contact_ticks.get(name, []))
        for name, pair in pairs.items()
    }
    result = {
        "clock": {"source_hz": HZ, "presentation_fps": FPS, "rows": TICKS, "duration_s": 4},
        "geometry": vars(geometry),
        "thresholds": {"geometry_m": GEOMETRY_EPS_M, "center_order_m": CENTER_MARGIN_M},
        "motion_metadata_hashes_match": motion_hashes_match(args.motion, stages),
        "stages": stages,
        "stages_5_and_6_byte_identical": {
            car: stages["5"]["tracks"][car]["sha256"] == stages["6"]["tracks"][car]["sha256"]
            for car in "AB"
        },
        "stage_6_contact_evidence": contact,
        "stage_6_on_minus_off": counterfactual(
            pairs["6"], pairs["6-off"], response["tick"] if response else None
        ),
        "elapsed_s": round(perf_counter() - start, 3),
        "numpy_version": np.__version__,
    }
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
