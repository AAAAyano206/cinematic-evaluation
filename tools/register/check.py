"""Fail-closed trajectory, support and damage regression gate for three rates."""
import argparse
from dataclasses import dataclass
import hashlib
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np


FRAMES, FPS = 480, 120
WINDOW_EPS, DAMAGE_EPS = 1e-6, 1e-7
NAMES = ("side", "curb", "roof")
LIMITS = {
    "head_position_m": .001, "head_rotation_deg": .1,
    "a_tail_position_m": .0096, "b_tail_position_m": .033, "tail_rotation_deg": .5,
    "a_all_position_m": .0096, "b_all_position_m": .033, "all_rotation_deg": 1.0,
    "a_all_roll_deg": .423, "b_all_roll_deg": 1.0, "end_roll_from_inverted_deg": 5.,
    "event_window_frames": 2, "continuous_start_frames": 2,
    "peak_load_relative": .15, "sample_load_delta_relative": .30,
    "roof_impulse_relative": .10, "cross_roof_set_m": .005,
    "door_change_m": .00005, "roof_tail_floor_m": 18.326,
    "inverted_slide_loss_m": .25, "inverted_deg": 175.,
}
SPRING_ROOT = Path(__file__).resolve().parents[2] / "2026-12-29-suspension"
SETTINGS = (
    "gain", "facets", "steer", "pedal", "height", "wall", "limit", "pairk", "pairc", "friction", "mass", "spring", "damper", "arm", "trip", "mu", "yield_n",
    "shock", "shell", "top", "roof_c", "pair", "bending", "rimstop", "curb",
    "curb_offset", "curb_angle", "speed", "seed", "scale", "series", "patch", "parameters",
    "config", "geometry", "asset", "registration", "roof_geometry", "curb_height",
)


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def load_array(npz, name, shape):
    a = npz[name]
    if a.shape != shape or a.dtype.kind not in "fiu" or not np.isfinite(a).all():
        raise ValueError(f"{name} must be finite real numeric data with shape {shape}")
    return a.astype(np.float64)


@dataclass
class Run:
    hz: int
    samples: np.ndarray
    duty: np.ndarray | None
    meta: dict
    hashes: dict


def load(run, *, baseline=False):
    p = run / "motion.npz" if run.is_dir() else run
    metadata = p.with_name("solve.json")
    meta = json.loads(metadata.read_text())
    if not isinstance(meta, dict):
        raise ValueError("solve.json must contain an object")
    hz = meta.get("hz")
    if type(hz) is not int or hz <= 0 or hz % FPS:
        raise ValueError("solve.json hz must be a positive integer multiple of 120")
    with np.load(p, allow_pickle=False) as npz:
        samples = load_array(npz, "teacher", (FRAMES, 28))
        duty = None if baseline else load_array(npz, "duty", (FRAMES, 3))
    if np.any(samples[:, 20:] < -WINDOW_EPS):
        raise ValueError("permanent damage and window load peaks must be nonnegative")
    if duty is not None:
        q = duty[:, 0]
        if (np.any(q != np.rint(q)) or np.any((q < 0) | (q > hz // FPS)) or
                np.any(duty[:, 1:] < -WINDOW_EPS)):
            raise ValueError("duty must contain valid integer top-load counts and nonnegative impulses")
    return Run(hz, samples, duty, meta, {"motion_sha256": digest(p), "solve_sha256": digest(metadata)})


def peak(values):
    idx = int(np.argmax(values))
    return {"frame": idx, "value": float(values[idx])}


def first(mask):
    indices = np.flatnonzero(mask)
    return int(indices[0]) if len(indices) else None


def suffix(mask):
    indices = np.flatnonzero(~mask)
    return int(indices[-1] + 1) if len(indices) else 0


def matrix(angles):
    y, p, r = angles.T
    cy, cp, cr = np.cos([y, p, r])
    sy, sp, sr = np.sin([y, p, r])
    return np.stack([
        cy*cp, -cy*sp*sr-sy*cr, -cy*sp*cr+sy*sr,
        sy*cp, -sy*sp*sr+cy*cr, -sy*sp*cr-cy*sr, sp, cp*sr, cp*cr,
    ], axis=1).reshape(-1, 3, 3)


def tilt(a):
    return np.degrees(np.arccos(np.clip(np.cos(a[:, 4])*np.cos(a[:, 5]), -1, 1)))


def summarize(run, baseline_start=None):
    a = run.samples
    events = {name: first(a[:, 25+i] > 0.) for i, name in enumerate(NAMES)}
    inverted = tilt(a) >= LIMITS["inverted_deg"]
    length = np.linalg.norm(np.diff(a[:, :2], axis=0), axis=1)
    if run.duty is not None:
        supported = run.duty[:, 0] == run.hz // FPS
        start = suffix(supported)
        roof_counts_mismatch = np.flatnonzero((run.duty[:, 0] > 0) != (a[:, 27] > 0)).tolist()
        measured_support_s = float(run.duty[:, 0].sum()/run.hz)
        roof_impulse = float(run.duty[:, 1].sum())
        # Each of the q loaded substeps is bounded by that window's stored peak.
        # Peaks are exported in float32, impulses are retained in float64.
        upper = run.duty[:, 0] * a[:, 27] / run.hz
        inconsistent_impulse = np.flatnonzero(
            (run.duty[:, 1] > upper * 1.000001 + 1e-6) |
            ((run.duty[:, 0] > 0) & (run.duty[:, 1] <= 0.))
        ).tolist()
    else:
        start = baseline_start
        supported = np.arange(FRAMES) >= start
        roof_counts_mismatch = None
        measured_support_s = None
        roof_impulse = None
        inconsistent_impulse = None
    inverted_start = suffix(supported & inverted)
    roof = a[:, 21:25]
    change = np.diff(roof, axis=0)
    door = a[:, 20]
    increments = np.diff(door)
    unsupported_roof_growth = np.flatnonzero(
        (change > DAMAGE_EPS).any(1) & (a[:-1, 27] <= 0.)
    ) + 1
    # State F+1 is the first state that can include damage from window F.
    unsupported_door_growth = np.flatnonzero((increments > DAMAGE_EPS) & (a[:-1, 25] <= 0.)) + 1
    start_door = first(door > DAMAGE_EPS)
    start_roof = first((roof > DAMAGE_EPS).any(1))
    active_side = np.flatnonzero(a[:, 25] > 0.)
    door_freeze = int(active_side[-1] + 1) if len(active_side) else 0
    return {
        "hz": run.hz, **run.hashes, "events": events,
        "frames": FRAMES, "last_pose_s": (FRAMES - 1)/FPS, "last_window_end_s": FRAMES/FPS,
        "head_xyz_m": a[0, :3].tolist(), "tail_xyz_m": a[-1, :3].tolist(),
        "head_roll_deg": float(np.degrees(a[0, 5])), "tail_roll_deg": float(np.degrees(a[-1, 5])),
        "tail_roll_travel_deg": float(np.degrees(np.unwrap(a[:, 5])[-1] - a[0, 5])),
        "tail_pitch_deg": float(np.degrees(a[-1, 4])),
        "tail_tilt_deg": float(tilt(a)[-1]),
        "load_peaks_n": {name: peak(a[:, 25+i]) for i, name in enumerate(NAMES)},
        "roof_full_suffix_frame": start,
        "roof_full_suffix_s": (FRAMES - start)/FPS,
        "roof_full_suffix_distance_m": float(length[start:].sum()),
        "roof_inverted_suffix_frame": inverted_start,
        "roof_inverted_suffix_distance_m": float(length[inverted_start:].sum()),
        "roof_supported_s": measured_support_s, "roof_impulse_ns": roof_impulse,
        "roof_duty_peak_disagreement_frames": roof_counts_mismatch,
        "roof_impulse_inconsistent_frames": inconsistent_impulse,
        "roof_first_set_frame": start_roof, "roof_max_set_m": float(roof.max()),
        "roof_shrink_frames": (np.flatnonzero((change < -DAMAGE_EPS).any(1)) + 1).tolist(),
        "roof_growth_without_load_frames": unsupported_roof_growth.tolist(),
        "door_first_set_frame": start_door, "door_tail_set_m": float(door[-1]),
        "door_shrink_frames": (np.flatnonzero(increments < -DAMAGE_EPS) + 1).tolist(),
        "door_growth_without_load_frames": unsupported_door_growth.tolist(),
        "door_post_contact_set_spread_m": float(np.ptp(door[door_freeze:])) if door_freeze < FRAMES else None,
    }


def motion_delta(x, y, offset):
    x, y = x[:, offset:offset+6], y[:, offset:offset+6]
    xyz = np.linalg.norm(x[:, :3]-y[:, :3], axis=1)
    trace = np.sum(matrix(x[:, 3:6])*matrix(y[:, 3:6]), axis=(1,2))
    rot = np.degrees(np.arccos(np.clip((trace-1)/2, -1, 1)))
    rx, ry = np.unwrap(x[:, 5]), np.unwrap(y[:, 5])
    roll = abs(np.degrees((rx-rx[0])-(ry-ry[0])))
    return {
        "position_m": {"head": float(xyz[0]), "tail": float(xyz[-1]), "peak": peak(xyz)},
        "rotation_deg": {"head": float(rot[0]), "tail": float(rot[-1]), "peak": peak(rot)},
        "unwrapped_roll_travel_deg": {"head": 0., "tail": float(roll[-1]), "peak": peak(roll)},
    }


def angle_separation_degrees(a, b):
    return abs((a-b+180.) % 360. - 180.)


def relative(a, b):
    return abs(a-b)/max(abs(a), abs(b), 1e-9)


def pair(a, b, ma, mb):
    x, y = a.samples, b.samples
    load_a = x[:, 25:28]
    load_b = y[:, 25:28]
    ref = np.maximum(1e-9, np.maximum(load_a.max(0), load_b.max(0)))
    force_diff = abs(load_a-load_b)
    return {
        "rates_hz": [a.hz, b.hz],
        "A": motion_delta(x, y, 0), "B": motion_delta(x, y, 10),
        "peak_load_relative_by_event": dict(zip(NAMES, (abs(load_a.max(0)-load_b.max(0))/ref).tolist())),
        "sample_peak_load_delta_n": {name: peak(force_diff[:, j]) for j,name in enumerate(NAMES)},
        "sample_peak_load_delta_relative": dict(zip(NAMES, (force_diff.max(0)/ref).tolist())),
        "contact_start_spread_frames": {
            k: abs(ma["events"][k]-mb["events"][k]) if None not in (ma["events"][k], mb["events"][k]) else None
            for k in NAMES
        },
        "continuous_top_start_delta_frames": abs(ma["roof_full_suffix_frame"]-mb["roof_full_suffix_frame"]),
        "roof_impulse_relative": relative(ma["roof_impulse_ns"], mb["roof_impulse_ns"]),
        "roof_set_max_delta_m": peak(abs(x[:, 21:25]-y[:, 21:25]).max(1)),
        "door_set_max_delta_m": peak(abs(x[:, 20]-y[:, 20])),
    }


def audit(runs, baseline, replay):
    if sorted(r.hz for r in runs) != [4800, 9600, 19200]:
        raise ValueError("the registered physics rates are 4800, 9600 and 19200 Hz")
    if replay.get("identical") is not True or replay.get("after_handoff_hz") != baseline.hz:
        raise ValueError("spring replay metadata is not bound to the expected verified baseline")
    start = replay["first_fully_supported_frame"]
    if type(start) is not int or not 0 <= start < FRAMES:
        raise ValueError("invalid spring continuous support start")
    bm = summarize(baseline, baseline_start=start)
    if abs(bm["roof_full_suffix_distance_m"]-replay["full_m"]) > .001:
        raise ValueError("spring poses and replay distance disagree")
    bm["roof_impulse_ns"] = replay["roof_impulse_ns"]
    bm["support_source"] = "prior verified spring replay, no duty array in archive"
    runs = sorted(runs, key=lambda r: r.hz)
    floor = bm["roof_inverted_suffix_distance_m"]-LIMITS["inverted_slide_loss_m"]
    checks = {}
    metas = [summarize(r) for r in runs]
    settings = {k:[r.meta.get(k) for r in runs] for k in SETTINGS if any(k in r.meta for r in runs)}
    # A nested config may explicitly carry the frequency as well as the top-level hz.
    settings = {k:[{key:value for key,value in v.items() if key not in ("hz", "substeps", "dt")}
                   if isinstance(v, dict) else v for v in values] for k,values in settings.items()}
    checks["settings_equal_when_recorded"] = all(values.count(values[0]) == 3 for values in settings.values())
    for run, m in zip(runs, metas):
        tag = f"hz{run.hz}."
        side, curb, roof = (m["events"][k] for k in NAMES)
        checks[tag+"events_in_order"] = None not in (side, curb, roof) and side < curb < roof
        checks[tag+"roof_count_matches_peak_windows"] = (not m["roof_duty_peak_disagreement_frames"]
                                                       and not m["roof_impulse_inconsistent_frames"])
        checks[tag+"roof_contact_and_slide"] = (
            m["roof_full_suffix_distance_m"] >= LIMITS["roof_tail_floor_m"] and
            m["roof_inverted_suffix_distance_m"] >= floor
        )
        checks[tag+"one_roll_and_inverted_end"] = (
            m["tail_tilt_deg"] >= LIMITS["inverted_deg"] and
            angle_separation_degrees(m["tail_roll_deg"], 180.) <= LIMITS["end_roll_from_inverted_deg"] and
            abs(abs(m["tail_roll_travel_deg"])-180.) <= 10.
        )
        checks[tag+"roof_damage_supported"] = (
            m["roof_first_set_frame"] is not None and not m["roof_shrink_frames"] and
            not m["roof_growth_without_load_frames"]
        )
        checks[tag+"door_damage_retained"] = (
            m["door_first_set_frame"] is not None and not m["door_shrink_frames"] and
            not m["door_growth_without_load_frames"] and
            m["door_post_contact_set_spread_m"] is not None and
            m["door_post_contact_set_spread_m"] <= DAMAGE_EPS
        )
        previous = {
            "A": motion_delta(run.samples, baseline.samples, 0),
            "B": motion_delta(run.samples, baseline.samples, 10),
            "door_set_max_delta_m": peak(abs(run.samples[:, 20]-baseline.samples[:, 20])),
            "roof_impulse_delta_rel": relative(m["roof_impulse_ns"], bm["roof_impulse_ns"]),
            "roll_direction_same": np.sign(m["tail_roll_travel_deg"]).item() == np.sign(bm["tail_roll_travel_deg"]).item(),
        }
        m["versus_spring"] = previous
        checks[tag+"spring_head_retained"] = all(
            previous[k]["position_m"]["head"] <= LIMITS["head_position_m"] and
            previous[k]["rotation_deg"]["head"] <= LIMITS["head_rotation_deg"] for k in ("A", "B")
        )
    comparisons = []
    for (a, ma), (b, mb) in combinations(zip(runs, metas), 2):
        result = pair(a, b, ma, mb)
        tag = f"{a.hz}_vs_{b.hz}."
        for name in ("A", "B"):
            motion = result[name]
            checks[tag+name+".motion"] = all((
                motion["position_m"]["head"] <= LIMITS["head_position_m"],
                motion["rotation_deg"]["head"] <= LIMITS["head_rotation_deg"],
                motion["position_m"]["tail"] <= LIMITS[name.lower()+"_tail_position_m"],
                motion["rotation_deg"]["tail"] <= LIMITS["tail_rotation_deg"],
                motion["position_m"]["peak"]["value"] <= LIMITS[name.lower()+"_all_position_m"],
                motion["rotation_deg"]["peak"]["value"] <= LIMITS["all_rotation_deg"],
                motion["unwrapped_roll_travel_deg"]["peak"]["value"] <= LIMITS[name.lower()+"_all_roll_deg"],
            ))
        checks[tag+"end_roll_spread"] = angle_separation_degrees(ma["tail_roll_deg"], mb["tail_roll_deg"]) <= LIMITS["end_roll_from_inverted_deg"]
        checks[tag+"events"] = (
            all(v is not None and v <= LIMITS["event_window_frames"] for v in result["contact_start_spread_frames"].values())
            and result["continuous_top_start_delta_frames"] <= LIMITS["continuous_start_frames"]
        )
        checks[tag+"loads"] = (
            max(result["peak_load_relative_by_event"].values()) <= LIMITS["peak_load_relative"] and
            max(result["sample_peak_load_delta_relative"].values()) <= LIMITS["sample_load_delta_relative"] and
            result["roof_impulse_relative"] <= LIMITS["roof_impulse_relative"]
        )
        checks[tag+"damage"] = (result["roof_set_max_delta_m"]["value"] <= LIMITS["cross_roof_set_m"]
                                 and result["door_set_max_delta_m"]["value"] <= LIMITS["door_change_m"])
        comparisons.append(result)
    failed = [k for k,v in checks.items() if not v]
    return {
        "schema": "register-dynamics-regression-v1", "decision": "reject" if failed else "independent_review_required",
        "grants_release": False, "thresholds": LIMITS, "spring_inverted_suffix_floor_m": floor,
        "baseline": bm, "runs": metas, "cross_frequency": comparisons, "checks": checks, "failed": failed,
        "compared_settings": sorted(settings),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, nargs=3, help="run directories or motion.npz paths, solve.json adjacent")
    parser.add_argument("--spring", type=Path, default=SPRING_ROOT/"spring")
    parser.add_argument("--spring-replay", type=Path, default=SPRING_ROOT/"replay.json")
    args = parser.parse_args()
    try:
        record = audit([load(r) for r in args.run], load(args.spring, baseline=True),
                       json.loads(args.spring_replay.read_text())["spring"])
    except (ValueError, OSError, KeyError, TypeError) as error:
        # OSError can include a private path. Emit only its type.
        error_text = type(error).__name__ if isinstance(error, OSError) else str(error)
        record = {"decision": "invalid_input", "grants_release": False, "error": error_text}
    print(json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False))
    return {"independent_review_required": 0, "reject": 1, "invalid_input": 2}[record["decision"]]


if __name__ == "__main__":
    sys.exit(main())
