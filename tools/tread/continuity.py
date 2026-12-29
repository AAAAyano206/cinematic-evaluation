#!/usr/bin/env python3
"""Audit two-car film-clock teacher trajectories with NumPy and the standard library."""

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import numpy as np

FPS = 120
SHAPE = (480, 28)
LOAD_NAMES = ("side_impact", "curb_trip", "roof")
DAMAGE_NAMES = ("door", "roof_rl", "roof_rr", "roof_fl", "roof_fr")
WHEEL_NAMES = ("fl", "fr", "rl", "rr")
LIMITS = {
    "load_on_n": 100.0,
    "load_off_n": 25.0,
    "negative_load_n": 1.0,
    "roll_started_deg": 15.0,
    "roll_side_deg": 90.0,
    "roll_inverted_deg": 150.0,
    "roll_hold_frames": 6,
    "roof_min_abs_tilt_deg": 75.0,
    "stop_speed_m_s": 0.5,
    "stop_hold_frames": 24,
    "damage_tolerance_mm": 0.5,
    "damage_load_margin_frames": 1,
    "max_position_step_m": 0.45,
    "max_speed_vector_step_m_s": 4.0,
    "max_unloaded_speed_vector_step_m_s": 0.8,
    "max_rotation_step_deg": 8.0,
    "max_wheel_phase_step_rad": 1.6,
    "max_wheel_phase_step_change_rad": 0.20,
    "wheel_frozen_step_rad": 0.005,
    "wheel_frozen_hold_frames": 12,
    "wheel_frozen_car_min_speed_m_s": 3.0,
}


def read_teacher(path):
    with np.load(path, allow_pickle=False) as archive:
        raw = archive["teacher"]
    if raw.shape != SHAPE or raw.dtype.kind not in "fiu":
        raise ValueError(f"teacher must be a real numeric array of shape {SHAPE}, got {raw.shape} {raw.dtype}")
    values = raw.astype(np.float64)
    if not np.isfinite(values).all():
        raise ValueError("teacher contains NaN or infinity")
    return values, hashlib.sha256(raw.tobytes(order="C")).hexdigest()


def runs(mask):
    edges = np.diff(np.r_[False, mask, False].astype(np.int8))
    return list(zip(np.flatnonzero(edges == 1).tolist(), np.flatnonzero(edges == -1).tolist()))


def frame_mark(frame):
    if frame is None:
        return None
    return {"frame": int(frame), "seconds": round(frame / FPS, 9)}


def first(mask, hold=1):
    return next((start for start, end in runs(mask) if end - start >= hold), None)


def alarm(flags, code, mask):
    matches = runs(mask)
    if matches:
        flags.append({"code": code, "count": int(np.count_nonzero(mask)),
                      "intervals_frame_half_open": matches})


def envelope(values):
    return {"max": float(np.max(values)), "p99": float(np.quantile(values, 0.99)),
            "max_frame": int(np.argmax(values))}


def contact_report(values):
    active = np.empty(SHAPE[0], dtype=bool)
    held = False
    for frame, sample in enumerate(values):
        threshold = LIMITS["load_off_n"] if held else LIMITS["load_on_n"]
        held = sample >= threshold
        active[frame] = held
    intervals = [
        {"start_frame": a, "end_frame_exclusive": b, "window_start_s": a / FPS,
         "window_end_s": b / FPS, "peak_n": float(values[a:b].max())}
        for a, b in runs(active)
    ]
    return active, {
        "first_nonzero_window": frame_mark(first(values > 0)),
        "first_screened_window": frame_mark(first(active)),
        "windows": intervals,
        "peak_n": float(values.max()),
        "peak_frame": int(values.argmax()) if active.any() else None,
    }


def within_load(mask, margin):
    return np.convolve(mask.astype(int), np.ones(2 * margin + 1, int), mode="same") > 0


def rotation_matrix(angles):
    yaw, pitch, roll = angles.T
    a, b, c = np.cos([yaw, pitch, roll])
    u, v, w = np.sin([yaw, pitch, roll])
    return np.stack([
        a*b, -a*v*w-u*c, -a*v*c+u*w,
        u*b, -u*v*w+a*c, -u*v*c-a*w,
        v, b*w, b*c,
    ], axis=1).reshape(-1, 3, 3)


def angle_steps(r):
    # The Frobenius inner product equals trace(R_previous.T @ R_current).
    trace = np.sum(r[1:] * r[:-1], axis=(1, 2))
    return np.r_[0.0, np.degrees(np.arccos(np.clip((trace - 1) / 2, -1, 1)))]


def audit_car(car, supported, flags, name):
    position, angles, wheels = car[:, :3], car[:, 3:6], car[:, 6:]
    velocity = np.diff(position, axis=0, prepend=position[:1]) * FPS
    velocity[0] = velocity[1]
    speed_xy = np.linalg.norm(velocity[:, :2], axis=1)
    speed_step = np.linalg.norm(np.diff(velocity, axis=0, prepend=velocity[:1]), axis=1)
    rotation = rotation_matrix(angles)
    turn = angle_steps(rotation)
    upright = rotation[:, 2, 2] > np.cos(np.radians(25))
    step = np.r_[0.0, np.linalg.norm(np.diff(position, axis=0), axis=1)]
    alarm(flags, f"{name}.position_step", step > LIMITS["max_position_step_m"])
    alarm(flags, f"{name}.rotation_step", turn > LIMITS["max_rotation_step_deg"])
    alarm(flags, f"{name}.velocity_step", speed_step > LIMITS["max_speed_vector_step_m_s"])
    alarm(flags, f"{name}.velocity_step_without_recorded_contact",
          (speed_step > LIMITS["max_unloaded_speed_vector_step_m_s"]) & ~supported)

    wheel_step = np.diff(wheels, axis=0, prepend=wheels[:1])
    wheel_step[0] = wheel_step[1]
    wheel_step_change = np.diff(wheel_step, axis=0, prepend=wheel_step[:1])
    wheel_report = {}
    for column, wheel in enumerate(WHEEL_NAMES):
        phase = wheel_step[:, column]
        change = wheel_step_change[:, column]
        label = f"{name}.wheel_{wheel}"
        alarm(flags, f"{label}.phase_jump", np.abs(phase) > LIMITS["max_wheel_phase_step_rad"])
        alarm(flags, f"{label}.phase_step_change", np.abs(change) > LIMITS["max_wheel_phase_step_change_rad"])
        frozen = (
            (np.abs(phase) < LIMITS["wheel_frozen_step_rad"]) & upright & ~supported
            & (speed_xy >= LIMITS["wheel_frozen_car_min_speed_m_s"])
        )
        sustained = [(a, b) for a, b in runs(frozen) if b - a >= LIMITS["wheel_frozen_hold_frames"]]
        if sustained:
            flags.append({"code": f"{label}.frozen_while_moving",
                          "count": sum(b - a for a, b in sustained),
                          "intervals_frame_half_open": sustained})
        wheel_report[wheel] = {
            "phase_span_rad": float(wheels[-1, column] - wheels[0, column]),
            "abs_phase_step_rad": envelope(np.abs(phase)),
            "abs_phase_step_change_rad": envelope(np.abs(change)),
            "reverse_samples": int(np.count_nonzero(phase < -LIMITS["wheel_frozen_step_rad"])),
        }
    return speed_xy, rotation, {
        "position_step_m": envelope(step),
        "rotation_step_deg": envelope(turn),
        "velocity_vector_step_m_s": envelope(speed_step),
        "max_speed_xy_m_s": float(speed_xy.max()),
        "final_speed_xy_m_s": float(speed_xy[-1]),
        "wheel_phase": wheel_report,
    }


def audit_damage(values, contacts, flags):
    result = {}
    tolerance = LIMITS["damage_tolerance_mm"]
    for column, name in enumerate(DAMAGE_NAMES):
        millimeters = 1000 * values[:, column]
        step = np.diff(millimeters, prepend=millimeters[:1])
        support = within_load(contacts[0 if column == 0 else 2],
                              LIMITS["damage_load_margin_frames"])
        unbacked = np.maximum(step, 0) * ~support
        setback = np.maximum.accumulate(millimeters) - millimeters
        alarm(flags, f"damage.{name}.reversal", setback > tolerance)
        alarm(flags, f"damage.{name}.negative", millimeters < -tolerance)
        if unbacked.sum() > tolerance:
            alarm(flags, f"damage.{name}.growth_without_recorded_load", unbacked > 1e-6)
        result[name] = {
            "initial_mm": float(millimeters[0]), "max_mm": float(millimeters.max()),
            "final_mm": float(millimeters[-1]), "max_drawdown_mm": float(setback.max()),
            "growth_without_recorded_load_mm": float(unbacked.sum()),
            "first_growth": frame_mark(first(millimeters - millimeters[0] > tolerance)),
        }
    return result


def analyze(path):
    rows, digest = read_teacher(path)
    flags = []
    contacts, events = zip(*(contact_report(rows[:, column]) for column in range(25, 28)))
    for column, name in enumerate(LOAD_NAMES, 25):
        alarm(flags, f"contact.{name}.negative", rows[:, column] < -LIMITS["negative_load_n"])
    guard = within_load(np.any(contacts, axis=0), 2)
    speed, rotation, car_a = audit_car(rows[:, :10], guard, flags, "a")
    _, _, car_b = audit_car(rows[:, 10:20], within_load(contacts[0], 2), flags, "b")
    damage = audit_damage(rows[:, 20:25], contacts, flags)

    # Absolute tilt from the body-up vector handles Euler wrap and yaw-independent pitch.
    tilt = np.degrees(np.arccos(np.clip(rotation[:, 2, 2], -1, 1)))
    continuous_roll = np.degrees(np.unwrap(rows[:, 5]))
    roll_events = {
        name: frame_mark(first(tilt >= LIMITS[key], LIMITS["roll_hold_frames"]))
        for name, key in (("tilt_15", "roll_started_deg"), ("side_90", "roll_side_deg"),
                          ("inverted_150", "roll_inverted_deg"))
    }
    onsets = [first(mask) for mask in contacts]
    active_onsets = [value for value in onsets if value is not None]
    missing_loads = [name for name, event in zip(LOAD_NAMES, onsets) if event is None]
    contact_chain = "ordered"
    if active_onsets != sorted(active_onsets):
        contact_chain = "out_of_order"
        flags.append({"code": "contact.order", "screened_first_windows": dict(zip(LOAD_NAMES, onsets))})
    elif missing_loads:
        contact_chain = "missing_events"
    elif len(set(active_onsets)) < len(active_onsets):
        contact_chain = "same_window_unresolved"
    roof_frame = onsets[2]
    slide = {"status": "roof_load_not_observed", "distance_xy_m": None, "stop": None}
    if roof_frame is not None:
        plausible = within_load(tilt >= LIMITS["roof_min_abs_tilt_deg"], 1)
        alarm(flags, "roof.load_while_insufficiently_tilted", contacts[2] & ~plausible)
        steps_xy = np.linalg.norm(np.diff(rows[roof_frame:, :2], axis=0), axis=1)
        stopped = speed <= LIMITS["stop_speed_m_s"]
        stopped[:roof_frame + 1] = False
        terminal_stop = next((a for a, b in runs(stopped)
                              if b == len(rows) and b - a >= LIMITS["stop_hold_frames"]), None)
        slide = {
            "status": "observed_terminal_stop" if terminal_stop is not None else "stop_not_observed",
            "distance_xy_m": float(steps_xy.sum()),
            "first_interval_speed_xy_m_s": float(speed[roof_frame + 1])
            if roof_frame + 1 < len(rows) else None,
            "final_speed_xy_m_s": float(speed[-1]),
            "stop": frame_mark(terminal_stop),
        }
    return {
        "status": "flagged" if flags else "no_continuity_flags",
        "teacher_sha256": digest, "shape": list(rows.shape), "fps": FPS,
        "state_last_s": (len(rows) - 1) / FPS, "load_window_end_s": len(rows) / FPS,
        "limits": LIMITS, "contacts": dict(zip(LOAD_NAMES, events)),
        "contact_chain": {"status": contact_chain, "missing_events": missing_loads},
        "roll_a": {**roll_events, "final_roll_deg": float(continuous_roll[-1]),
                   "final_tilt_deg": float(tilt[-1]), "max_abs_roll_deg": float(np.max(np.abs(continuous_roll)))},
        "slide_a": slide, "damage_a": damage, "cars": {"a": car_a, "b": car_b},
        "flags": flags,
    }


def compare(candidate, baseline):
    offsets = {}
    for name in LOAD_NAMES:
        before = baseline["contacts"][name]["first_screened_window"]
        after = candidate["contacts"][name]["first_screened_window"]
        offsets[name] = after["frame"] - before["frame"] if before and after else None
    return {
        "baseline_teacher_sha256": baseline["teacher_sha256"],
        "first_load_frame_delta": offsets,
        "final_tilt_delta_deg": candidate["roll_a"]["final_tilt_deg"] - baseline["roll_a"]["final_tilt_deg"],
        "a_final_speed_xy_delta_m_s": candidate["cars"]["a"]["final_speed_xy_m_s"]
        - baseline["cars"]["a"]["final_speed_xy_m_s"],
        "damage_final_delta_mm": {
            name: candidate["damage_a"][name]["final_mm"] - baseline["damage_a"][name]["final_mm"]
            for name in DAMAGE_NAMES
        },
        "baseline_slide_status": baseline["slide_a"]["status"],
        "baseline_flags": [item["code"] for item in baseline["flags"]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    try:
        result = analyze(args.path)
        if args.baseline:
            result["comparison"] = compare(result, analyze(args.baseline))
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, EOFError, zipfile.BadZipFile) as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}, allow_nan=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
