"""Score a saved Coupled four-second motion package without running its solver."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from zipfile import BadZipFile

import numpy as np

sys.dont_write_bytecode = True
CONTACT = Path(__file__).resolve().parents[1] / "2026-12-30-contact"
TOP = CONTACT / "solver/top1/motion.npz"
spec = importlib.util.spec_from_file_location("contact_motion_audit", CONTACT / "audit.py")
contact = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contact)

EVENTS = (("side", 3), ("curb", 0), ("roof", 1))
SLIDE_MIN_M = 17.088894118352364
PEAK_SCREEN_RATIO = 1.15
IMPULSE_EPS = 1e-6
VELOCITY_EPS = 1e-6


def spans(mask):
    boundaries = np.diff(np.r_[False, mask, False].astype(np.int8))
    return [[int(a), int(b)] for a, b in zip(np.flatnonzero(boundaries == 1),
                                            np.flatnonzero(boundaries == -1))]


def peak(series, mask, fps):
    indices = np.flatnonzero(mask)
    if not len(indices):
        return None
    frame = int(indices[np.argmax(series[indices])])
    return dict(frame=frame, time_s=frame / fps, value=float(series[frame]))


def load_motion(path, hz_override):
    meta = contact.metadata(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    declared = meta.get("motion_sha256", meta.get("metrics", {}).get("motion_sha256"))
    if declared is not None and digest != declared:
        raise ValueError("motion digest disagrees with solve.json")
    with np.load(path, allow_pickle=False) as pack:
        poses = contact.array(pack, "teacher", (480, 28))
        loads = contact.array(pack, "loads", (480, 20))
        duty = [contact.array(pack, key, (480, 3), optional=True) for key in ("duty", "duty_b")]
        cap = contact.array(pack, "cap", (480, 2, 16), optional=True)
        roof = contact.array(pack, "roof", (480, 2, 16, 16), optional=True)
        fps, hz, hz_source = contact.clock(pack, meta, hz_override)
    if fps != 120:
        raise ValueError("expected 480 frame-start states at 120 Hz")
    if np.any(loads[:, [0, 1, 2, 3, 10, 11, 12, 13]] < 0.):
        raise ValueError("contact window peaks must be nonnegative")
    return digest, poses, loads, duty, cap, roof, fps, hz, hz_source


def invalid_roof_duty(duty, loads, count):
    steps, impulse, pair = duty.T
    bad = ((steps < 0.) | (steps != np.rint(steps)) | (impulse < 0.) | (pair < 0.)
           | ((steps > 0) != (loads[:, 1] > 0)) | ((steps > 0) != (impulse > 0)))
    if count is not None:
        bad |= (steps > count) | (impulse > steps * loads[:, 1] / (count * 120) * 1.000001
                                  + IMPULSE_EPS)
    return np.flatnonzero(bad).tolist()


def rebound(loads, roof, full, fps):
    positive = np.flatnonzero(roof)
    if not len(positive):
        return None
    after = np.arange(len(roof)) >= positive[0]
    vz = loads[:, 8]
    rising = after & (vz > VELOCITY_EPS)
    lost = after & ~roof
    shell = loads[:, 2] > 0.
    gaps = spans(lost)
    return dict(
        upward_windows=spans(rising), upward_peak_m_s=peak(vz, rising, fps),
        no_roof_windows=gaps, roof_returns_at_frames=[end for _, end in gaps if end < len(roof)],
        upward_without_roof_windows=spans(rising & lost),
        upward_without_roof_peak_m_s=peak(vz, rising & lost, fps),
        upward_without_roof_with_shell_windows=spans(rising & lost & shell),
        upward_without_roof_or_shell_windows=spans(rising & lost & ~shell),
        fully_supported_windows=None if full is None else spans(after & full),
    )


def score(path, reference, hz_override=None):
    digest, poses, loads, duty, cap, roof, fps, hz, hz_source = load_motion(path, hz_override)
    ref_digest, _, ref_loads, *_ = load_motion(reference, None)
    fail, missing, flags = [], [], []
    count = None if hz is None else round(hz / fps)
    a = loads[:, :10]
    b = loads[:, 10:]
    events = {}
    for name, column in EVENTS:
        series = a[:, column]
        windows = spans(series > 0)
        base = float(ref_loads[:, column].max())
        largest = peak(series, series > 0., fps)
        events[name] = dict(first_frame=windows[0][0] if windows else None,
                            first_s=windows[0][0] / fps if windows else None, peak_n=largest,
                            positive_windows=windows, reference_peak_n=base,
                            peak_ratio_to_reference=largest["value"] / base if largest and base else None,
                            above_reference_screen_windows=spans(series > PEAK_SCREEN_RATIO * base)
                            if base > 0. else None)
        if base > 0. and np.any(series > PEAK_SCREEN_RATIO * base):
            flags.append(f"{name}_peak_above_reference_screen")
    onset = [events[name]["first_frame"] for name, _ in EVENTS]
    if any(index is None for index in onset) or not onset[0] < onset[1] < onset[2]:
        fail.append("side_curb_roof_order")
    disagree = np.flatnonzero(np.any(~np.isclose(poses[:, 25:28], a[:, [3, 0, 1]],
                                                 atol=.01, rtol=1e-6), axis=1)).tolist()
    if disagree:
        fail.append("teacher_load_peaks_disagree")

    closure = {}
    for i, car in enumerate(("A", "B")):
        if duty[i] is None:
            missing.append(f"{car}_roof_duty_and_impulse")
            continue
        block = (a, b)[i]
        invalid = invalid_roof_duty(duty[i], block, count)
        roof_error = None if roof is None else float(np.abs(roof[:, i, :, 1].sum(1) - duty[i][:, 1]).max())
        if invalid or (roof_error is not None and roof_error > IMPULSE_EPS):
            fail.append(f"{car}_roof_telemetry_inconsistent")
        closure[car] = dict(invalid_duty_windows=invalid, roof_impulse_ns=float(duty[i][:, 1].sum()),
                            pair_impulse_ns=float(duty[i][:, 2].sum()), max_node_impulse_error_ns=roof_error)
    pair_diff = ~np.isclose(a[:, 3], b[:, 3], atol=.01, rtol=1e-6)
    if duty[0] is not None and duty[1] is not None:
        for block, record in zip((a, b), duty):
            pair_diff |= ((record[:, 2] > 0.) != (block[:, 3] > 0.))
            pair_diff |= record[:, 2] > block[:, 3] / fps * 1.000001 + IMPULSE_EPS
        pair_diff |= ~np.isclose(duty[0][:, 2], duty[1][:, 2], atol=IMPULSE_EPS, rtol=1e-6)
    pair_bad = np.flatnonzero(pair_diff).tolist()
    if pair_bad:
        fail.append("paired_side_load_inconsistent")

    tilt = np.degrees(np.arccos(np.clip(np.cos(poses[:, 4]) * np.cos(poses[:, 5]), -1., 1.)))
    tilt_b = np.degrees(np.arccos(np.clip(np.cos(poses[:, 14]) * np.cos(poses[:, 15]), -1., 1.)))
    if tilt_b.max() >= 12. or np.any(b[:, 1] > 0.):
        fail.append("B_upright_without_roof_load")
    full = (duty[0][:, 0] == count) if count is not None and duty[0] is not None else None
    supported = None if full is None else contact.slide(poses[:, :3], tilt, full, fps)
    if hz is None:
        missing.append("integration_hz")
    if supported is not None and supported["net_m"] < SLIDE_MIN_M:
        fail.append("A_supported_inverted_slide")
    bounce = rebound(a, a[:, 1] > 0., full, fps)
    if bounce and bounce["no_roof_windows"]:
        flags.append("A_roof_load_lost_after_first_contact")

    door = contact.damage(poses[:, 20], a[:-1, 3] > 0.)
    door.update(freeze_start_frame=177, freeze_spread_mm=float(np.ptp(poses[177:, 20]) * 1000.))
    if (door["shrink_frames"] or door["unsupported_growth_frames"]
            or door["freeze_spread_mm"] > contact.EPS * 1000 or np.any(poses[:, 20] < -contact.EPS)):
        fail.append("A_door_damage_not_frozen")
    permanent = {}
    if cap is None:
        missing.append("roof_permanent_deformation")
    else:
        for i, car in enumerate(("A", "B")):
            prior_load = ((a, b)[i][:-1, 1, None] > 0.) if roof is None else roof[:-1, i, :, 0] > 0.
            record = contact.damage(cap[:, i], prior_load)
            record["support_scope"] = "car_roof" if roof is None else "roof_node"
            record["final_by_node_mm"] = (cap[-1, i] * 1000.).tolist()
            permanent[car] = record
            if record["shrink_frames"] or record["unsupported_growth_frames"] or np.any(cap[:, i] < -contact.EPS):
                fail.append(f"{car}_roof_permanent_damage_history")

    return dict(schema="fusion-motion-score-v1", motion_sha256=digest, reference_sha256=ref_digest,
                decision="reject" if fail else "incomplete" if missing else "review",
                failed=fail, diagnostic_flags=flags, missing_evidence=missing,
                frames=len(poses), fps=fps, duration_s=len(poses) / fps, hz=hz, hz_source=hz_source,
                event_sample="half_open_window_after_frame_start", velocity_sample="window_end",
                thresholds=dict(inverted_min_top_axis_deg=contact.INVERTED_DEG, slide_min_m=SLIDE_MIN_M,
                                door_freeze_tolerance_mm=contact.EPS * 1000., peak_screen_ratio=PEAK_SCREEN_RATIO),
                events=events, telemetry=dict(cars=closure, paired_side_invalid_windows=pair_bad,
                                             teacher_peak_mismatch_windows=disagree),
                A_motion=dict(supported_inverted_suffix=supported,
                              pose_only_inverted_suffix=contact.slide(poses[:, :3], tilt, None, fps),
                              pose_inverted_windows=spans(tilt >= contact.INVERTED_DEG),
                              final_tilt_deg=float(tilt[-1]), final_speed_xy_m_s=float(np.linalg.norm(a[-1, 6:8]))),
                B_motion=dict(max_tilt_deg=float(tilt_b.max()), roof_load_windows=spans(b[:, 1] > 0.)),
                damage=dict(A_door=door, B_door_channel="not_exported", roof_permanent=permanent),
                A_rebound=bounce)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("motion", type=Path)
    parser.add_argument("--reference", type=Path, default=TOP, help="reference motion for peak screening")
    parser.add_argument("--hz", type=float, help="integration rate when motion has no adjacent solve.json")
    args = parser.parse_args()
    try:
        report = score(args.motion, args.reference, args.hz)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, BadZipFile, EOFError) as error:
        print(json.dumps(dict(decision="invalid_input", error=str(error)), ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
